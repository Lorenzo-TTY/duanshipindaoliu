/* LIVEFLOW Quant Studio · 工作台 (dashboard) */
(function () {
  'use strict';
  var LF = window.LF;
  var U = LF.util;

  function kpiHTML(k, i) {
    var colors = { cyan: 'var(--cyan)', orange: 'var(--orange)', blue: 'var(--blue)', purple: 'var(--purple)', yellow: 'var(--yellow)', green: 'var(--green)' };
    var c = colors[k.color] || 'var(--cyan)';
    return '<article class="kpi" style="--kc:' + c + '" data-kpi="' + U.esc(k.id) + '">' +
      '<div class="kpi-top"><span class="kpi-label">' + U.esc(k.label) + '</span>' +
      '<span class="kpi-ico">' + LF.icon(k.icon || 'activity', 14) + '</span></div>' +
      '<div class="kpi-val">' + U.esc(k.value) + (k.unit ? '<small>' + U.esc(k.unit) + '</small>' : '') + '</div>' +
      '<div class="kpi-note">' + U.esc(k.note) + '</div>' +
      '</article>';
  }

  function phoneHTML(cover, fid, tier, dei, tierM, deiM) {
    return '<div class="phone"><img src="' + U.esc(cover) + '" alt="案例 ' + fid + ' 视频关键帧" loading="lazy">' +
      '<div class="phone-cap"><b>#' + U.esc(fid) + ' · 内容口径 ' + U.esc(tier) + '</b>内容 DEI ' + U.esc(dei) +
      (deiM ? ' · 实测 ' + U.esc(tierM || '—') + ' ' + U.esc(deiM) : '') + '</div></div>';
  }

  function heatRow(c) {
    var dims = [
      { id: 'D-A', key: 'share', color: 'var(--cyan)' },
      { id: 'D-B', key: 'efficiency', color: 'var(--blue)' },
      { id: 'D-C', key: 'scale_capacity', color: 'var(--purple)' },
      { id: 'D-D', key: 'traffic_ability', color: 'var(--yellow)' }
    ];
    var cells = dims.map(function (d, idx) {
      var v = (c.weights && c.weights[idx]) || 0;
      var ratio = U.clamp((v - 0.04) / (0.48 - 0.04), 0, 1);
      var hc = LF.charts.heatColor(ratio, d.color);
      var fg = hc.dark ? '#0B1220' : '#EAF1FB';
      return '<td style="background:' + hc.bg + ';color:' + fg + '" title="' + d.id + ' 权重 ' + v.toFixed(4) + '">' + v.toFixed(3) + '</td>';
    }).join('');
    return '<tr><td>' + U.esc(c.cls) + '<small>' + U.esc(c.intent) + '</small></td>' + cells +
      '<td class="cal ' + (c.prior_only ? 'off' : 'on') + '">' + (c.prior_only ? '先验' : '校准') + '</td></tr>';
  }

  function recentCard(rc) {
    var tierCls = 'tier tier-' + rc.tier;
    var mt = rc.tier_measured;
    return '<article class="case-card" data-case-fid="' + U.esc(rc.fid) + '" tabindex="0" role="button" aria-label="打开案例 ' + U.esc(rc.fid) + ' 详情">' +
      '<div class="case-cover"><img src="' + U.esc(rc.cover) + '" alt="" loading="lazy"><span class="tier ' + tierCls + ' case-tier">' + U.esc(rc.tier) + '</span></div>' +
      '<div class="case-body">' +
      '<div class="case-top"><span class="case-fid">#' + U.esc(rc.fid) + '</span><span class="case-name">' + U.esc(rc.archetype_label) + '</span>' +
      '<span class="badge badge-sm">' + U.esc(rc.intent_label) + '</span></div>' +
      '<div class="case-meta"><span>批次 ' + U.esc(rc.batch) + '</span><span>真实 Y ' + (rc.y == null ? '—' : U.esc(U.num(rc.y, 1)) + '%') + '</span></div>' +
      '<div class="case-dei"><b>' + U.esc(U.num(rc.dei, 2)) + '</b><span>内容口径 ' + U.esc(rc.tier) + '</span>' +
      (mt ? '<span class="badge badge-sm" style="margin-left:4px">实测 ' + U.esc(mt) + ' ' + U.esc(U.num(rc.dei_measured, 2)) + '</span>' : '') + '</div>' +
      '<div class="case-sum">' + U.esc(rc.summary || '') + '</div>' +
      '</div></article>';
  }

  function render(ctx) {
    var d = ctx.data || {};
    var wb = d.workbench || {};
    var model = d.model || {};
    var samples = d.samples || [];
    var online = LF.api.state.online;
    var kpis = wb.kpis || [];
    var hist = wb.dei_hist || { bins: [], thresholds: [] };
    var tierCounts = wb.tier_counts || {};
    var recent = wb.recent_cases || [];
    var actions = wb.quick_actions || [];
    var classes = (model.classes || []).filter(function (c) { return c.cls === 'K1' || c.cls === 'K2'; }).slice(0, 6);
    var coverage = wb.coverage || {};
    var th = model.thresholds || {};
    var tierOrder = ['S', 'A', 'B', 'C', 'D'];
    var tierColors = { S: 'var(--orange)', A: 'var(--cyan)', B: 'var(--blue)', C: 'var(--muted)', D: 'var(--purple)' };
    var totalTier = tierOrder.reduce(function (a, t) { return a + (tierCounts[t] || 0); }, 0) || 1;

    var html = '' +
      '<div class="page" data-page="dashboard">' +
      '<div class="page-head">' +
      '<div><div class="kicker">WORKBENCH · 工作台</div>' +
      '<h1 class="page-title">量化工作台 <span class="badge badge-cyan">54 样本 · 5 批次</span> <span class="badge badge-orange">DEI 有效 35/54</span></h1>' +
      '<div class="page-sub">一屏掌握内置冻结模型的关键数字、样本分布与最近诊断案例；所有图表随筛选联动，全部离线渲染。</div></div>' +
      '<div class="page-actions">' +
      '<button class="btn" type="button" data-act="refresh">' + LF.icon('refresh', 15) + '刷新数据</button>' +
      '<a class="btn" href="#/cases">' + LF.icon('cases', 15) + '案例库</a>' +
      '<a class="btn btn-primary" href="#/analyze">' + LF.icon('play', 15) + '开始分析</a>' +
      '</div></div>' +

      /* hero */
      '<section class="hero">' +
      '<div class="hero-inner">' +
      '<div class="hero-copy">' +
      '<span class="hero-kicker">' + LF.icon('spark', 13) + ' LIVEFLOW QUANT STUDIO · v2.0.0-FROZEN</span>' +
      '<h2 class="hero-title">把每一条导流短视频，<br>拆成<em>可解释的分数</em>与<em>可执行的改写</em></h2>' +
      '<p class="hero-desc">内置 daoliu-quant 多因子模型：拆解 → 分类（K1–K6 × A/B/C）→ 4 维 DEI → 类内建议。指标池 I1–I9、三层权重与冻结阈值全部内置，无需额外导入。</p>' +
      '<div class="hero-facts">' +
      '<div class="hero-fact"><b>54</b><span>真实样本</span></div>' +
      '<div class="hero-fact"><b>17</b><span>L1 主目标</span></div>' +
      '<div class="hero-fact"><b>85.4%</b><span>E 批 pairwise</span></div>' +
      '<div class="hero-fact"><b>4 × 9</b><span>维度 × 指标</span></div>' +
      '</div>' +
      '<div class="hero-actions">' +
      '<a class="btn btn-primary btn-lg" href="#/analyze">' + LF.icon('upload', 16) + '上传视频 / 粘贴文案</a>' +
      '<a class="btn btn-lg" href="#/assistant">' + LF.icon('chat', 16) + '问 AI 助手</a>' +
      '</div></div>' +
      '<div class="hero-visual">' +
      (recent[0] ? phoneHTML(recent[0].cover, recent[0].fid, recent[0].tier, U.num(recent[0].dei, 2)) : '') +
      (recent[1] ? phoneHTML(recent[1].cover, recent[1].fid, recent[1].tier, U.num(recent[1].dei, 2)) : '') +
      (recent[2] ? phoneHTML(recent[2].cover, recent[2].fid, recent[2].tier, U.num(recent[2].dei, 2)) : '') +
      '</div></div></section>' +

      (!online ? '<div class="ai-banner" style="margin-bottom:14px">' + LF.icon('database', 15) +
        '<span><b>离线数据</b> · 当前使用内置冻结数据渲染（54 样本 / model_spec_v2 / skill 元数据）。启动本地服务后将自动切换 <code class="mono">/api</code> 数据源。</span>' +
        '<span class="spacer"></span><button class="btn btn-sm" type="button" data-act="refresh">' + LF.icon('refresh', 13) + '重连本机 API</button></div>' : '') +

      /* KPI */
      '<section class="grid grid-kpis" style="margin-bottom:14px">' + kpis.map(kpiHTML).join('') + '</section>' +

      /* histogram + tier donut */
      '<div class="grid grid-23" style="margin-bottom:14px">' +
      '<section class="panel">' +
      '<div class="panel-head"><div><div class="panel-title"><span class="ico">' + LF.icon('chart', 15) + '</span>DEI 分布与分档阈值</div>' +
      '<div class="panel-sub">54 条样本 · 类内 DEI（均值 ' + U.num(hist.mean, 1) + ' / 中位 ' + U.num(hist.median, 1) + ' / SD ' + U.num(hist.sd, 1) + '）；虚线 = 参考分布百分位阈值</div></div>' +
      '<div class="panel-tools"><a class="panel-link" href="#/model">阈值口径' + LF.icon('arrowUpRight', 12) + '</a></div></div>' +
      '<div class="chart-canvas-wrap"><canvas id="chDeiHist" aria-label="DEI 分布直方图"></canvas></div>' +
      LF.charts.scaleBar(th) +
      '<div class="legend">' +
      '<span class="lg-item"><i style="background:var(--orange)"></i>S ≥ 67.04</span>' +
      '<span class="lg-item"><i style="background:var(--cyan)"></i>A ≥ 54.90</span>' +
      '<span class="lg-item"><i style="background:var(--blue)"></i>B ≥ 46.02</span>' +
      '<span class="lg-item"><i style="background:var(--muted)"></i>C ≥ 38.52</span>' +
      '<span class="lg-item"><i style="background:var(--purple)"></i>D &lt; 38.52</span>' +
      '<span class="lg-item faint">coverage &lt; 0.75 不给有效 DEI</span>' +
      '</div></section>' +

      '<section class="panel">' +
      '<div class="panel-head"><div><div class="panel-title"><span class="ico blue">' + LF.icon('target', 15) + '</span>分档结构</div>' +
      '<div class="panel-sub">S/A/B/C/D 五档样本量</div></div></div>' +
      '<div class="chart-canvas-wrap" style="max-width:250px;margin:0 auto"><canvas id="chTierDonut" aria-label="DEI 分档分布环形图"></canvas></div>' +
      '<div class="kv" style="margin-top:12px">' +
      tierOrder.map(function (t) {
        var n = tierCounts[t] || 0;
        var pct = (n / totalTier * 100);
        return '<div class="kv-row"><span class="k"><span class="tier tier-' + t + '">' + t + '</span> <span style="margin-left:6px">' + ({ S: '标杆', A: '优秀', B: '合格', C: '待优化', D: '低效' }[t]) + '</span></span>' +
          '<span class="v">' + n + ' <span class="faint">· ' + pct.toFixed(1) + '%</span></span></div>';
      }).join('') +
      '</div>' +
      '<div class="chart-note">阈值口径：参考分布百分位（有效参考样本 35 条）。分档只用于排序/诊断，不做点预测。</div>' +
      '</section></div>' +

      /* heatmap thumb + recent cases */
      '<div class="grid grid-23" style="margin-bottom:14px">' +
      '<section class="panel">' +
      '<div class="panel-head"><div><div class="panel-title"><span class="ico purple">' + LF.icon('grid', 15) + '</span>类别 × 维度权重热力图 <span class="badge badge-sm">缩略</span></div>' +
      '<div class="panel-sub">K×意图 条件化维度权重（行和=1）；绿 = 数据方向校准，灰 = 先验（K3–K6 未校准）</div></div>' +
      '<div class="panel-tools"><a class="panel-link" href="#/model">查看 18 行全部' + LF.icon('arrowUpRight', 12) + '</a></div></div>' +
      '<div style="overflow-x:auto"><table class="heat" aria-label="类别维度权重热力图缩略">' +
      '<thead><tr><th>类别 · 意图</th><th>D-A 份额</th><th>D-B 效率</th><th>D-C 规模承接</th><th>D-D 流量</th><th>校准</th></tr></thead>' +
      '<tbody>' + classes.map(heatRow).join('') + '</tbody></table></div>' +
      '<div class="heat-legend"><span>全局维度权重 · D-A 0.4025 / D-B 0.2670 / D-C 0.2209 / D-D 0.1096</span>' +
      '<span>·</span><span>intent 调整 A +0.03 / C −0.03（D-A）</span></div>' +
      '</section>' +

      '<section class="panel">' +
      '<div class="panel-head"><div><div class="panel-title"><span class="ico orange">' + LF.icon('activity', 15) + '</span>最近诊断案例</div>' +
      '<div class="panel-sub">5 个端到端样例（含真实拆解与建议）</div></div>' +
      '<div class="panel-tools"><a class="panel-link" href="#/cases">全部 54 条' + LF.icon('arrowRight', 12) + '</a></div></div>' +
      '<div class="stack" style="gap:8px">' + recent.map(recentCard).join('') + '</div>' +
      '</section></div>' +

      /* quick actions + coverage/versions */
      '<div class="grid grid-12" style="margin-bottom:14px">' +
      '<section class="panel">' +
      '<div class="panel-head"><div><div class="panel-title"><span class="ico">' + LF.icon('zap', 15) + '</span>快捷入口</div>' +
      '<div class="panel-sub">三条主路径：拆解视频 / 粘贴特征 / 对话问数</div></div></div>' +
      '<div class="quick">' + actions.map(function (a) {
        return '<button class="qa" type="button" data-route="' + U.esc(a.route) + '">' +
          '<span class="qa-ico">' + LF.icon(a.icon, 18) + '</span>' +
          '<span style="min-width:0"><span class="qa-t">' + U.esc(a.title) + '</span><span class="qa-d">' + U.esc(a.desc) + '</span></span>' +
          '<span class="qa-arrow">' + LF.icon('arrowRight', 16) + '</span></button>';
      }).join('') + '</div>' +
      '<div class="divider"></div>' +
      '<div class="kv">' +
      '<div class="kv-row"><span class="k">模型版本</span><span class="v">model_spec_v2 · ' + U.esc(model.model_version || '2.0.0-frozen') + '</span></div>' +
      '<div class="kv-row"><span class="k">内置 skill</span><span class="v">daoliu-quant · ' + U.esc(d.skill && d.skill.version || '2.0.0-frozen') + '</span></div>' +
      '<div class="kv-row"><span class="k">DeepSeek</span><span class="v">' + (online && LF.api.state.deepseekEnabled ? '已配置（服务端）' : '离线规则助手（无 Key 自动降级）') + '</span></div>' +
      '<div class="kv-row"><span class="k">数据口径</span><span class="v">L1 主目标 = 视频引流占比（视频XX%）</span></div>' +
      '</div></section>' +

      '<section class="panel">' +
      '<div class="panel-head"><div><div class="panel-title"><span class="ico blue">' + LF.icon('database', 15) + '</span>指标池覆盖 n / 54</div>' +
      '<div class="panel-sub">覆盖不足 → 该维度仅用先验或内容代理</div></div>' +
      '<div class="panel-tools"><a class="panel-link" href="#/model">结构图' + LF.icon('arrowUpRight', 12) + '</a></div></div>' +
      '<div class="stack" style="gap:2px">' +
      (model.indicators || []).map(function (ind) {
        var n = coverage[ind.id] != null ? coverage[ind.id] : ind.n;
        var pct = Math.round(n / 54 * 100);
        var col = n >= 40 ? 'var(--green)' : n >= 24 ? 'var(--cyan)' : 'var(--orange)';
        return '<div class="bar-row"><span class="bar-lab"><b>' + U.esc(ind.id) + '</b><span class="ellipsis" title="' + U.esc(ind.name) + '">' + U.esc(ind.name.slice(0, 6)) + '</span></span>' +
          '<span class="bar-track"><span class="bar-fill" style="width:' + pct + '%;--bc:' + col + '"></span></span>' +
          '<span class="bar-val">' + n + '/54</span></div>';
      }).join('') +
      '</div>' +
      '<div class="chart-note">I6/I7 覆盖 54；I8/I9 仅 12 条（弱证据，权重受硬约束）。</div>' +
      '</section></div>' +

      '<div class="note" style="margin-top:2px">' + LF.icon('info', 14) + ' 口径提醒：DEI 是 4 维多因子测量（份额/效率/规模承接/流量能力），不等于成交额/ROI；E 批金标 pairwise 85.4% 含构成性效度，不能解读为预测准确率。</div>' +
      '</div>';

    ctx.el.innerHTML = html;

    // ---- charts
    var c1 = ctx.el.querySelector('#chDeiHist');
    if (c1) LF.charts.histogram(c1, { bins: hist.bins || [], thresholds: hist.thresholds || [], mean: hist.mean, height: 288 });
    var c2 = ctx.el.querySelector('#chTierDonut');
    if (c2) LF.charts.donut(c2, {
      data: tierOrder.map(function (t) { return { label: t, value: tierCounts[t] || 0, color: LF.charts.tierColor(t) }; }),
      height: 190, centerValue: '54', centerLabel: '样本总量'
    });

    // ---- events
    ctx.el.querySelectorAll('[data-act="refresh"]').forEach(function (btn) {
      btn.addEventListener('click', function () { LF.refreshApi(true); });
    });
    ctx.el.querySelectorAll('[data-route]').forEach(function (btn) {
      btn.addEventListener('click', function () { location.hash = btn.getAttribute('data-route'); });
    });
    ctx.el.querySelectorAll('[data-case-fid]').forEach(function (card) {
      function open() { location.hash = '#/cases?fid=' + card.getAttribute('data-case-fid'); }
      card.addEventListener('click', open);
      card.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } });
    });
  }

  LF.pages.dashboard = { render: render };
})();
