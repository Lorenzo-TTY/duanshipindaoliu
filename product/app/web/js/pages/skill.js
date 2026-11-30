/* LIVEFLOW Quant Studio · 技能与评测 (skill) */
(function () {
  'use strict';
  var LF = window.LF;
  var U = LF.util;

  function data() { return (LF.data && LF.data.skill) || {}; }
  function archeColor(k) {
    return { K1: 'var(--orange)', K2: 'var(--cyan)', K3: 'var(--blue)', K4: 'var(--purple)', K5: 'var(--yellow)', K6: 'var(--pink)' }[k] || 'var(--cyan)';
  }

  function statCard(val, unit, label, note, color) {
    return '<div class="stat-card" style="--sc:' + color + '"><div class="stat-val">' + U.esc(val) + (unit ? '<small>' + U.esc(unit) + '</small>' : '') + '</div>' +
      '<div class="stat-lab">' + U.esc(label) + '</div><div class="stat-note">' + U.esc(note || '') + '</div></div>';
  }

  function render(ctx) {
    var s = data();
    var v = s.validation || {};
    var sk = s || {};
    var ver = sk.version || '2.0.0-frozen';
    var tests = sk.tests || 48;
    var evals = sk.evals || 18;
    var schemas = sk.schemas || 8;
    var tax = sk.taxonomy || { archetypes: [], intents: [] };
    var workflow = sk.workflow || [];
    var v2flow = sk.v2_workflow || [];
    var cat = sk.category || { packs: [], extend_steps: [] };
    var guardrails = sk.guardrails || [];

    ctx.el.innerHTML = '<div class="page" data-page="skill">' +
      '<div class="page-head"><div><div class="kicker">SKILL & EVAL · 技能与评测</div>' +
      '<h1 class="page-title">技能与评测 <span class="badge badge-cyan">daoliu-quant ' + U.esc(ver) + '</span></h1>' +
      '<div class="page-sub">内置 skill（无需额外导入）：v2 多因子模型 + 视频拆解 + 先分类 + DEI 对拍 + 品类扩展框架；48 单测 / 18 eval 全绿。</div></div>' +
      '<div class="page-actions"><a class="btn" href="#/model">' + LF.icon('model', 15) + '模型口径</a>' +
      '<a class="btn btn-primary" href="#/analyze?sample=43">' + LF.icon('play', 15) + '复现样例 43</a></div></div>' +

      /* skill hero */
      '<section class="panel" style="margin-bottom:14px;padding:0;overflow:hidden">' +
      '<div style="display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:0">' +
      '<div style="padding:22px 24px">' +
      '<div class="hero-kicker" style="margin-bottom:12px">' + LF.icon('skill', 13) + ' BUILT-IN SKILL · v2.0.0-FROZEN</div>' +
      '<h2 style="font-size:22px;margin-bottom:8px">daoliu-quant <span class="faint" style="font-size:13px;font-weight:500">抖音直播导流短视频量化诊断</span></h2>' +
      '<p class="small muted" style="line-height:1.8;max-width:580px">把一条导流短视频拆成 <b style="color:var(--txt)">可解释特征 →（先分类）→ 多因子 DEI → 分档 → 类内优化建议 → 诊断报告</b>；保留 v1 两维评分卡兼容。模型与 skill 完整内置在产品中，离线可运行。</p>' +
      '<div class="page-meta" style="margin-top:14px">' +
      '<span class="badge badge-cyan">version ' + U.esc(ver) + '</span>' +
      '<span class="badge">v1 兼容 1.0-frozen</span>' +
      '<span class="badge">zero-dependency · Python 3.10+</span>' +
      '<span class="badge">Pack: beauty_base 1.0.0</span>' +
      '<span class="badge badge-orange">暂不覆盖非底妆品类（需 category pack）</span>' +
      '</div>' +
      '<div class="kv" style="margin-top:14px;max-width:600px">' +
      '<div class="kv-row"><span class="k">SKILL.md</span><span class="v">app/skill/SKILL.md</span></div>' +
      '<div class="kv-row"><span class="k">固定工作流</span><span class="v">7 步 · 每步有校验门</span></div>' +
      '<div class="kv-row"><span class="k">包体积</span><span class="v">' + U.esc(sk.files || 198) + ' files · ≤' + U.num(sk.size_mb || 4, 2) + 'MB</span></div>' +
      '</div></div>' +
      '<div style="padding:16px 18px;border-left:1px solid var(--line);background:rgba(6,12,24,.35)">' +
      '<div class="panel-title" style="margin-bottom:8px"><span class="ico">' + LF.icon('activity', 15) + '</span>处理流程</div>' +
      '<div style="overflow-x:auto">' + LF.charts.skillFlowSVG() + '</div>' +
      '</div></div></section>' +

      /* stats */
      '<section class="stat-grid" style="margin-bottom:14px">' +
      statCard(tests, ' 个', '单元测试', 'v1 39 + v2 9 · 全绿', 'var(--cyan)') +
      statCard(evals, ' / ' + evals, '评测用例', 'v1 13 + v2 5 · 18/18 PASS', 'var(--green)') +
      statCard(schemas, ' 个', 'JSON Schema', '输入/中间产物/报告契约', 'var(--blue)') +
      statCard('54/54', '', '分类 replay', 'primary 与 intent family 全对', 'var(--purple)') +
      '</section>' +

      '<div class="grid grid-2" style="margin-bottom:14px">' +
      /* v2 capabilities */
      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico">' + LF.icon('layers', 15) + '</span>v2 三项新增能力</div>' +
      '<div class="panel-sub">拆解 / 先分类 / 多因子 DEI</div></div></div>' +
      '<div class="stack" style="gap:10px">' +
      '<div class="mini-panel"><div class="mini-title"><span class="dot"></span>① 视频拆解 decompose_video.py</div>' +
      '<div class="small muted" style="line-height:1.75">抽帧 + ffmpeg 场景检测 + 镜头列表 + 四阶段对齐（S1 钩子 / S2 产品 / S3 机制 / S4 CTA）+ 关键帧；无文案时输出 <code class="mono">no_transcript=true</code> 与语义编码模板。</div>' +
      '<div class="chart-note">验证：43 → ' + U.esc(v.decompose_43 || '34 帧 / 12 镜头 / 6 分段') + '；31 → ' + U.esc(v.decompose_31 || '29 帧 / 15 镜头 / 5 分段') + '</div></div>' +
      '<div class="mini-panel"><div class="mini-title"><span class="dot" style="background:var(--purple)"></span>② 先分类 classify_video.py</div>' +
      '<div class="small muted" style="line-height:1.75">Gate 准入 + 严格优先级：K6&gt;K3&gt;K1&gt;K5&gt;K4&gt;K2，输出 K1–K6 内容形态 × A/B/C 导流意图（B1 挂车 / B2 搜索橱窗），含置信度、触发证据与双标签 0.7/0.3。</div>' +
      '<div class="chart-note">55 行 Golden replay：primary 54/54、intent family 54/54（K6 19/21 意图 UNKNOWN）</div></div>' +
      '<div class="mini-panel"><div class="mini-title"><span class="dot" style="background:var(--orange)"></span>③ 多因子 DEI score.py --engine v2</div>' +
      '<div class="small muted" style="line-height:1.75">4 效果维度 + 9 指标 + 5 内容因子 + 类别条件化权重（18 行矩阵）+ 7:3 实测/代理融合 + ±20% 敏感性 + 置信度/覆盖率。</div>' +
      '<div class="chart-note">' + U.esc(v.dei_parity || '') + '</div></div>' +
      '</div></section>' +

      /* 7-step workflow */
      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico blue">' + LF.icon('code', 15) + '</span>固定 7 步工作流 + 校验门</div>' +
      '<div class="panel-sub">每步可单独运行，也可 pipeline.py 一步到位（退出码 0 成功 / 3 降级 / 2 拒绝 / 1 错误）</div></div></div>' +
      '<div class="steps">' + workflow.map(function (w) {
        return '<div class="step"><div class="step-n">STEP ' + w.step + '</div><div class="step-t">' + U.esc(w.name) + '</div>' +
          '<div class="step-c">' + U.esc(w.cmd) + '</div><div class="step-g">' + U.esc(w.gate) + '</div></div>';
      }).join('') + '</div>' +
      '<div class="divider"></div>' +
      '<div class="mini-title"><span class="dot" style="background:var(--purple)"></span>v2 扩展流程（在 v1 特征之上）</div>' +
      '<div class="v2flow">' + v2flow.map(function (t, i) { return '<div class="v2step"><span class="v2n">' + (i + 1) + '</span><span>' + U.esc(t) + '</span></div>'; }).join('') + '</div>' +
      '</section></div>' +

      /* taxonomy */
      '<section class="panel" style="margin-bottom:14px"><div class="panel-head"><div><div class="panel-title"><span class="ico">' + LF.icon('grid', 15) + '</span>类别体系：内容形态 K1–K6 × 导流意图 A/B/C</div>' +
      '<div class="panel-sub">类别 × 意图决定类内权重与建议优先级（taxonomy_v2_spec）</div></div></div>' +
      '<div class="tax-grid">' + tax.archetypes.map(function (a) {
        return '<div class="tax-card" style="--tc:' + archeColor(a.id) + '"><span class="tc-k">' + U.esc(a.id) + '</span>' +
          '<div class="tc-n">' + U.esc(a.name) + '</div><div class="tc-d">' + U.esc(a.desc) + '</div></div>';
      }).join('') + '</div>' +
      '<div class="grid grid-3" style="margin-top:10px">' + (tax.intents || []).map(function (it) {
        return '<div class="mini-panel"><div class="mini-title"><span class="dot" style="background:var(--blue)"></span>' + U.esc(it.id) + ' · ' + U.esc(it.name) + '</div>' +
          '<div class="small muted">' + U.esc(it.desc) + '</div></div>';
      }).join('') + '</div></section>' +

      /* category extension + validation */
      '<div class="grid grid-2" style="margin-bottom:14px">' +
      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico purple">' + LF.icon('book', 15) + '</span>品类兼容（category pack）</div>' +
      '<div class="panel-sub">同一套特征/脚本/流程，换品类只改配置不改代码</div></div></div>' +
      '<div class="kv" style="margin-bottom:10px">' +
      (cat.packs || []).map(function (p) {
        return '<div class="kv-row"><span class="k">' + U.esc(p.name) + '</span><span class="v">' + U.esc(p.id) + ' · v' + U.esc(p.version) + ' · <span class="green">' + U.esc(p.status) + '</span></span></div>';
      }).join('') + '</div>' +
      '<div class="v2flow">' + (cat.extend_steps || []).map(function (t, i) { return '<div class="v2step"><span class="v2n">' + (i + 1) + '</span><span>' + U.esc(t) + '</span></div>'; }).join('') + '</div>' +
      '<div class="chart-note">' + U.esc(cat.fallback_policy || '') + '</div></section>' +

      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico">' + LF.icon('check', 15) + '</span>验证与对拍（frozen）</div>' +
      '<div class="panel-sub">可复跑：unittest discover + evals/run_eval.py</div></div></div>' +
      '<div class="kv">' + [
        ['拆解 43', v.decompose_43], ['拆解 31', v.decompose_31], ['分类 replay', v.classify_replay],
        ['DEI 对拍', v.dei_parity], ['评测', v.evals], ['单元测试', v.tests]
      ].filter(function (x) { return x[1]; }).map(function (x) {
        return '<div class="kv-row"><span class="k">' + U.esc(x[0]) + '</span><span class="v" style="max-width:60%;text-align:right;white-space:normal">' + U.esc(x[1]) + '</span></div>';
      }).join('') + '</div>' +
      '<div class="divider"></div>' +
      '<div class="mini-title"><span class="dot" style="background:var(--orange)"></span>5 样例 v1 / v2 分数</div>' +
      '<div class="scroll-x"><table class="data" style="min-width:400px"><thead><tr><th>fid</th><th class="num">v1</th><th class="num">v2 DEI</th><th>v2 档</th></tr></thead><tbody>' +
      Object.keys(v.v2_scores || {}).map(function (fid) {
        var c = (LF.data.cases || {})[fid];
        return '<tr style="cursor:pointer" data-fid="' + fid + '"><td class="fid">#' + fid + '</td>' +
          '<td class="num">' + U.num(v.v1_scores[fid], 2) + '</td><td class="num" style="color:var(--cyan)">' + U.num(v.v2_scores[fid], 2) + '</td>' +
          '<td><span class="tier tier-' + (c ? c.dei.tier : 'B') + '">' + (c ? c.dei.tier : '—') + '</span></td></tr>';
      }).join('') + '</tbody></table></div>' +
      '</section></div>' +

      /* guardrails */
      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico orange">' + LF.icon('shield', 15) + '</span>硬性边界（skill 内置 guardrails）</div>' +
      '<div class="panel-sub">产品与报告对外必须保留</div></div></div>' +
      '<div class="grid grid-2" style="gap:6px 18px">' + guardrails.map(function (g, i) {
        return '<div class="evidence-item" style="align-items:flex-start;padding:7px 9px"><span class="ev-dot" style="margin-top:5px"></span><span>' + U.esc(g) + '</span></div>';
      }).join('') + '</div>' +
      '<div class="note" style="margin-top:12px">' + LF.icon('info', 14) + ' 产品内置版本与交付 skill 一致（VERSION = ' + U.esc(ver) + '）；运行时不依赖 deliverables/skills 外部路径，完整副本位于 app/skill/。</div>' +
      '</section></div>';

    // sample rows click -> analyze
    ctx.el.querySelectorAll('tr[data-fid]').forEach(function (tr) {
      tr.addEventListener('click', function () { location.hash = '#/analyze?sample=' + tr.getAttribute('data-fid'); });
    });
  }

  LF.pages.skill = { render: render };
})();
