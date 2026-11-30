/* LIVEFLOW Quant Studio · 案例库 (cases) */
(function () {
  'use strict';
  var LF = window.LF;
  var U = LF.util;
  var DIM_KEYS = ['share', 'efficiency', 'scale_capacity', 'traffic_ability'];
  var DIM_CODE = { share: 'D-A', efficiency: 'D-B', scale_capacity: 'D-C', traffic_ability: 'D-D' };
  var DIM_NAME = { share: '导流份额', efficiency: '引流效率', scale_capacity: '规模与承接', traffic_ability: '流量能力' };
  var DIM_COL = { share: 'var(--cyan)', efficiency: 'var(--blue)', scale_capacity: 'var(--purple)', traffic_ability: 'var(--yellow)' };
  var STAGE_NAME = { S1: '钩子/开场', S2: '产品介绍', S3: '机制/证明', S4: '行动引导' };
  var STAGE_COL = { S1: 'var(--cyan)', S2: 'var(--blue)', S3: 'var(--purple)', S4: 'var(--orange)' };
  var GRADE_LABEL = { L1: 'L1 主目标', L2: 'L2 弱标签', L3: 'L3 弱标签', aux: 'aux 辅助', excluded: 'excluded 排除' };
  var SEM_LABEL = { video: '视频占比金标', platform: '平台穿透率', feed: '付费/feed 占比', unknown_mid: '未知/待核(中)', unknown_low: '未知/待核(低)', mismatch: '口径冲突' };
  var state = { q: '', batch: {}, arch: {}, intent: {}, tier: {}, validOnly: false, sortKey: 'fid', sortDir: 1 };

  function data() { return (LF.data && LF.data.samples) || []; }
  function cases() { return (LF.data && LF.data.cases) || {}; }
  function model() { return (LF.data && LF.data.model) || {}; }
  function caseOf(fid) { return cases()[String(fid)] || null; }

  function intentFamily(s) {
    var v = s.intent;
    if (v == null) return '—';
    if (typeof v === 'object') v = v.family || v.primary || v.id;
    v = String(v);
    if (v === 'B1' || v === 'B2') return 'B';
    return v.toUpperCase();
  }
  function intentLabel(s) {
    var fam = intentFamily(s);
    if (fam === 'A') return 'A 强进房';
    if (fam === 'B') return 'B 弱进房';
    if (fam === 'C') return 'C 无意图';
    return s.intent_label || fam;
  }
  function archLabel(s) {
    var names = model().arch_names || {};
    return names[s.archetype] || s.archetype_label || s.archetype || '—';
  }
  function tierOf(s) { return s.tier || s.deitier || '—'; }
  function deiOf(s) { return s.dei != null ? Number(s.dei) : null; }
  function contentDei(s) {
    if (s.dei_content != null) return Number(s.dei_content);
    if (s.dei_measured != null) return null;
    return s.dei != null ? Number(s.dei) : null;
  }
  function measuredDei(s) { return s.dei_measured != null ? Number(s.dei_measured) : null; }
  function contentTier(s) { return s.tier_content || (s.dei_measured == null ? s.tier : null); }
  function measuredTier(s) { return s.tier_measured || (s.dei_measured != null ? s.tier : null); }
  function dispTier(s) { return measuredTier(s) || s.tier || '—'; }
  function v1Of(s) {
    if (s.v1 == null || isNaN(Number(s.v1))) return null;
    var v = Number(s.v1);
    return v > 100 ? null : v;
  }
  function dimsOf(s) {
    var Z = s.Z || {};
    return DIM_KEYS.map(function (k) {
      var v = Z[k] != null ? Z[k] : (Z[DIM_CODE[k]] != null ? Z[DIM_CODE[k]] : null);
      return { key: k, code: DIM_CODE[k], name: DIM_NAME[k], value: v == null ? null : Number(v) };
    });
  }
  function indOf(s) {
    var I = s.I || {};
    return ['I1', 'I2', 'I3', 'I4', 'I5', 'I6', 'I7', 'I8', 'I9'].map(function (id) {
      var v = I[id] != null ? I[id] : null;
      return { id: id, value: v == null ? null : Number(v) };
    });
  }

  function filtered() {
    var q = state.q.trim().toLowerCase();
    return data().filter(function (s) {
      if (q && !(String(s.fid).indexOf(q) >= 0 || String(s.brand || '').toLowerCase().indexOf(q) >= 0 || String(s.archetype_label || '').indexOf(q) >= 0)) return false;
      if (Object.keys(state.batch).length && !state.batch[s.batch]) return false;
      if (Object.keys(state.arch).length && !state.arch[s.archetype]) return false;
      if (Object.keys(state.intent).length && !state.intent[intentFamily(s)]) return false;
      if (Object.keys(state.tier).length && !state.tier[tierOf(s)]) return false;
      if (state.validOnly && !s.valid) return false;
      return true;
    });
  }
  function sortRows(rows) {
    var k = state.sortKey, dir = state.sortDir;
    return rows.slice().sort(function (a, b) {
      function val(s) {
        if (k === 'fid') return Number(s.fid);
        if (k === 'batch') return s.batch || '';
        if (k === 'archetype') return s.archetype || '';
        if (k === 'intent') return intentFamily(s);
        if (k === 'dei') return contentDei(s) == null ? -1 : contentDei(s);
        if (k === 'dei_measured') return measuredDei(s) == null ? -1 : measuredDei(s);
        if (k === 'dei_global') return s.dei_global == null ? -1 : Number(s.dei_global);
        if (k === 'tier') return 'SABC D'.indexOf(tierOf(s));
        if (k === 'y') return s.y == null ? -1 : Number(s.y);
        if (k === 'coverage') return s.coverage == null ? -1 : Number(s.coverage);
        if (k === 'duration') return s.duration_s == null ? -1 : Number(s.duration_s);
        if (k === 'v1') return s.v1 == null ? -1 : Number(s.v1);
        return 0;
      }
      var va = val(a), vb = val(b);
      if (va < vb) return -1 * dir;
      if (va > vb) return 1 * dir;
      return 0;
    });
  }

  function tableHTML(rows) {
    var head = [
      { k: 'fid', t: 'fid' }, { k: 'batch', t: '批次' }, { k: 'archetype', t: '内容形态' }, { k: 'intent', t: '意图' },
      { k: 'y', t: '真实 Y%', num: true }, { k: 'dei', t: 'DEI 内容口径', num: true }, { k: 'dei_measured', t: 'DEI 实测口径', num: true }, { k: 'dei_global', t: 'DEI 全局', num: true },
      { k: 'tier', t: '分档' }, { k: 'coverage', t: '覆盖度', num: true }, { k: 'duration', t: '时长(s)', num: true },
      { k: 'v1', t: 'v1 评分(0-100)', num: true }
    ];
    return '<div class="table-wrap"><table class="data" id="caseTable">' +
      '<thead><tr>' + head.map(function (h) {
        var arr = state.sortKey === h.k ? (state.sortDir > 0 ? '▲' : '▼') : '';
        var title = h.k === 'y' ? '真实 Y：短视频引流占比（y_share_pct，%）；A/B 批部分为弱标签或穿透率，请看数据等级列' : h.k === 'v1' ? 'v1 内容导流力（0–100，勾子 0.8 + 画面 0.2）' : h.k === 'dei' ? '内容评估口径 DEI（仅 5 个精选案例有值）' : h.k === 'dei_measured' ? '实测校准口径 DEI（有实测指标时）' : '';
        return '<th class="sortable ' + (h.num ? 'num' : '') + '" data-k="' + h.k + '"' + (title ? ' title="' + U.esc(title) + '"' : '') + '>' + h.t + '<span class="arr">' + arr + '</span></th>';
      }).join('') + '<th>数据等级</th><th>来源口径</th></tr></thead>' +
      '<tbody>' + rows.map(function (s) {
        var tier = tierOf(s);
        var yText;
        if (s.y_metric && ['share', 'weak', 'penetration', 'paid', 'none'].indexOf(s.y_metric) >= 0 && ['share', 'weak'].indexOf(s.y_metric) < 0) {
          yText = '<span class="tag ' + (s.y_metric === 'penetration' || s.y_metric === 'paid' ? 'warn' : 'off') + '" title="' + U.esc(s.y_share_label || s.y_metric_label || '无份额 Y') + '">非导流 Y · ' + U.esc(s.y_metric === 'penetration' ? '穿透率' : s.y_metric === 'paid' ? '付费占比' : '参考') + '</span>';
        } else if (s.y == null) {
          yText = '<span class="faint">—</span>';
        } else {
          yText = U.num(s.y, 1) + '%' + (s.y_metric === 'weak' ? ' <span class="xs faint">弱</span>' : '');
        }
        var y = yText;
        var grade = s.grade || '';
        var gradeTag = grade === 'L1' ? '<span class="tag ok">L1</span>' : grade === 'aux' || grade === 'excluded' ? '<span class="tag off">' + U.esc(grade) + '</span>' : '<span class="tag warn">' + U.esc(grade) + '</span>';
        var sem = s.sem || '';
        var semTag = sem === 'video' ? '<span class="tag ok">视频占比</span>' : sem === 'platform' ? '<span class="tag warn">穿透率</span>' : sem === 'feed' ? '<span class="tag warn">付费占比</span>' : '<span class="tag off">' + U.esc(SEM_LABEL[sem] || '未知') + '</span>';
        var feat = caseOf(s.fid) ? ' <span class="tag ok" title="含完整拆解/建议">样例</span>' : '';
        var v1v = v1Of(s);
        return '<tr data-fid="' + U.esc(s.fid) + '" tabindex="0">' +
          '<td class="fid">#' + U.esc(s.fid) + feat + '</td>' +
          '<td>' + U.esc(s.batch || '—') + '</td>' +
          '<td><span class="tag">' + U.esc(s.archetype || '') + ' ' + U.esc(archLabel(s)) + '</span>' +
          (s.archetype_detected && s.archetype_detected !== s.archetype ? ' <span class="tag warn" title="系统识别口径，与冻结模型口径不同">识别：' + U.esc(s.archetype_detected) + '</span>' : '') +
          (s.dual_label ? ' <span class="tag warn" title="双标签：主 0.7 / 次 0.3">双</span>' : '') + '</td>' +
          '<td>' + U.esc(intentLabel(s)) + '</td>' +
          '<td class="num">' + y + '</td>' +
          '<td class="num" style="color:var(--txt);font-weight:700">' + (contentDei(s) == null ? '<span class="faint">—</span>' : contentDei(s).toFixed(2)) +
          (contentTier(s) ? ' <span class="tier tier-' + U.esc(contentTier(s)) + '" style="height:16px;min-width:16px;font-size:9px;padding:0 4px">' + U.esc(contentTier(s)) + '</span>' : '') + '</td>' +
          '<td class="num">' + (measuredDei(s) == null ? '<span class="faint">—</span>' : measuredDei(s).toFixed(2)) + '</td>' +
          '<td class="num">' + (s.dei_global == null ? '—' : U.num(s.dei_global, 2)) + '</td>' +
          '<td><span class="tier tier-' + U.esc(dispTier(s)) + '">' + U.esc(dispTier(s)) + '</span>' + (measuredTier(s) ? ' <span class="xs faint">实测</span>' : '') + '</td>' +
          '<td class="num">' + (s.coverage == null ? '—' : (Number(s.coverage) * 100).toFixed(0) + '%') + '</td>' +
          '<td class="num">' + (s.duration_s == null ? '—' : U.num(s.duration_s, 1)) + '</td>' +
          '<td class="num">' + (v1v == null ? '<span class="faint">—</span>' : v1v.toFixed(1)) + (s.v1_tier ? ' <span class="faint xs">' + U.esc(s.v1_tier) + '</span>' : '') + '</td>' +
          '<td>' + gradeTag + '</td>' +
          '<td>' + semTag + '</td>' +
          '</tr>';
      }).join('') + '</tbody></table></div>' +
      '<div class="table-foot"><span>共 <b style="color:var(--cyan)">' + rows.length + '</b> / ' + data().length + ' 条 · 点击行查看详情抽屉 · 可点表头排序</span>' +
      '<span>真实 Y = 视频引流占比（y_share_pct）；A/B 批部分列实为平台穿透率/feed 占比（弱标签），请看「数据等级 / 来源口径」列；内容口径 DEI 仅 5 个精选案例有值，其余以实测口径为准。</span></div>';
  }

  function chipsHTML(key, label, options) {
    return '<div class="fgroup" style="display:flex;align-items:center;gap:7px;flex-wrap:wrap"><span class="lbl" style="width:56px;color:var(--faint)">' + label + '</span><div class="chips">' +
      options.map(function (o) {
        var on = !!state[key][o.v];
        return '<button class="chip ' + (on ? 'active' : '') + '" type="button" data-filter="' + key + '" data-val="' + U.esc(o.v) + '">' +
          (o.dot ? '<span class="chip-dot" style="--cc:' + o.dot + '"></span>' : '') + U.esc(o.t) + (o.n != null ? ' <span class="cnt">' + o.n + '</span>' : '') + '</button>';
      }).join('') + '</div></div>';
  }

  function drawerHTML(s) {
    var c = caseOf(s.fid);
    var tier = dispTier(s);
    var dei = contentDei(s);
    var dims = dimsOf(s);
    var inds = indOf(s);
    var hasCase = !!c;
    var head = '<div class="drawer-cover">' + (hasCase ? '<img src="assets/cases/' + U.esc(s.fid) + '/cover.jpg" alt="">' : '<div style="display:grid;place-items:center;height:100%;color:var(--faint)">' + LF.icon('file', 22) + '</div>') + '</div>' +
      '<div style="min-width:0;flex:1"><div class="drawer-title">案例 #' + U.esc(s.fid) + ' <span class="tier tier-' + U.esc(tier) + '">' + U.esc(tier) + '</span>' +
      (hasCase ? '<span class="badge badge-cyan badge-sm">精选样例</span>' : '') + '</div>' +
      '<div class="drawer-sub"><span>模型口径：<b style="color:var(--cyan)">' + U.esc(archLabel(s)) + '</b></span><span>意图 ' + U.esc(intentLabel(s)) + '</span><span>批次 ' + U.esc(s.batch) + '</span></div>' +
      '<div class="drawer-sub"><span>' + (s.archetype_detected && s.archetype_detected !== s.archetype ? '系统识别：' + U.esc(s.archetype_detected) + (s.dual_label ? '（含双标签）' : '') : '系统识别与模型口径一致') + '</span><span>' + (s.dual_label ? '双标签 0.7/0.3' : '') + '</span></div>' +
      '<div class="drawer-sub"><span>真实 Y ' + (s.y == null ? '—' : U.num(s.y, 1) + '%') + '</span><span>' + U.esc(GRADE_LABEL[s.grade] || s.grade || '') + '</span><span>' + U.esc(SEM_LABEL[s.sem] || '') + '</span></div>' +
      '</div>';

    var overview = '<div class="result-grid" style="gap:10px">' +
      '<div class="mini-panel"><div class="mini-title"><span class="dot"></span>DEI 双口径</div>' +
      '<div class="kv" style="margin-top:4px">' +
      '<div class="kv-row"><span class="k"><span class="caliber-pill content" style="font-size:9px">内容评估</span></span><span class="v">' + U.num(contentDei(s), 2) + '</span></div>' +
      '<div class="kv-row"><span class="k"><span class="caliber-pill measured" style="font-size:9px">实测校准</span></span><span class="v">' + (measuredDei(s) == null ? '—' : U.num(measuredDei(s), 2)) + '</span></div>' +
      '<div class="kv-row"><span class="k">类内分档</span><span class="v"><span class="tier tier-' + U.esc(tier) + '">' + U.esc(tier) + '</span></span></div>' +
      '<div class="kv-row"><span class="k">全局权重版</span><span class="v">' + U.num(s.dei_global, 2) + '</span></div>' +
      '<div class="kv-row"><span class="k">覆盖度</span><span class="v">' + (s.coverage == null ? '—' : (Number(s.coverage) * 100).toFixed(0) + '%') + '</span></div>' +
      '<div class="kv-row"><span class="k">v1 内容导流力</span><span class="v">' + U.num(s.v1, 2) + '</span></div>' +
      '<div class="kv-row"><span class="k">DEI 有效性</span><span class="v">' + (s.valid ? '有效（覆盖≥75%）' : '无效/参考') + '</span></div></div>' +
      '<div class="chart-note">内容评估=只看视频本身（置信度较低）；实测校准=加入直播间真实指标（更准，需商家提供）。两者不可直接比大小。</div></div>' +
      '<div class="mini-panel"><div class="mini-title"><span class="dot" style="background:var(--orange)"></span>真实 Y 与来源</div>' +
      '<div class="kv">' +
      '<div class="kv-row"><span class="k">真实 Y（视频引流占比）</span><span class="v" style="color:var(--cyan)">' + (s.y == null ? '—' : U.num(s.y, 1) + '%') + '</span></div>' +
      '<div class="kv-row"><span class="k">置信度</span><span class="v">' + U.esc(s.y_conf || '—') + '</span></div>' +
      '<div class="kv-row"><span class="k">数据等级</span><span class="v">' + U.esc(s.grade || '—') + '</span></div>' +
      '<div class="kv-row"><span class="k">口径</span><span class="v">' + U.esc(SEM_LABEL[s.sem] || '—') + '</span></div>' +
      '<div class="kv-row"><span class="k">训练集</span><span class="v">' + U.esc(s.train_set || '—') + '</span></div></div>' +
      (s.brand ? '<div class="chart-note">品牌：' + U.esc(s.brand) + ' · 品类：' + U.esc(s.category || '—') + ' · 时长 ' + U.num(s.duration_s, 1) + 's</div>' : '') +
      '</div></div>';

    var dimsPanel = '<div class="mini-panel span2"><div class="mini-title"><span class="dot" style="background:var(--blue)"></span>4 维维度分（类内权重口径）</div>' +
      dims.map(function (d) {
        return '<div class="bar-row"><span class="bar-lab"><b>' + d.code + '</b><span>' + d.name + '</span></span>' +
          '<span class="bar-track"><span class="bar-fill" style="width:' + U.clamp(d.value || 0, 0, 100) + '%;--bc:' + DIM_COL[d.key] + '"></span></span>' +
          '<span class="bar-val">' + (d.value == null ? '—' : d.value.toFixed(1)) + '</span></div>';
      }).join('') +
      (s.W ? '<div class="chart-note">类内权重：D-A ' + U.num(s.W.share, 4) + ' / D-B ' + U.num(s.W.efficiency, 4) + ' / D-C ' + U.num(s.W.scale_capacity, 4) + ' / D-D ' + U.num(s.W.traffic_ability, 4) + '</div>' : '') +
      '</div>';

    var indPanel = '<div class="mini-panel span2"><div class="mini-title"><span class="dot" style="background:var(--cyan)"></span>I1–I9（批次内百分位）</div>' +
      '<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px 14px">' +
      inds.map(function (i) {
        return '<div class="bar-row" style="grid-template-columns:26px minmax(0,1fr) 40px"><span class="bar-lab"><b>' + i.id + '</b></span>' +
          '<span class="bar-track"><span class="bar-fill" style="width:' + U.clamp(i.value || 0, 0, 100) + '%"></span></span>' +
          '<span class="bar-val">' + (i.value == null ? '—' : i.value.toFixed(1)) + '</span></div>';
      }).join('') + '</div></div>';

    var contentPanel = '';
    var content = s.content || {};
    var cKeys = [['hook', '钩子力'], ['pain', '痛点力'], ['proof', '证明力'], ['mech', '机制力'], ['cta', 'CTA'], ['struct', '结构力'], ['visual', '画面力']];
    if (Object.keys(content).length) {
      contentPanel = '<div class="mini-panel span2"><div class="mini-title"><span class="dot" style="background:var(--green)"></span>内容因子（0–100）</div>' +
        cKeys.map(function (k) {
          return '<div class="bar-row"><span class="bar-lab"><b>' + k[1] + '</b></span>' +
            '<span class="bar-track"><span class="bar-fill" style="width:' + U.clamp(content[k[0]] || 0, 0, 100) + '%;--bc:var(--green)"></span></span>' +
            '<span class="bar-val">' + (content[k[0]] == null ? '—' : U.num(content[k[0]], 1)) + '</span></div>';
        }).join('') + '</div>';
    }

    var decompPanel = '';
    if (c && c.input && c.input.stage_timeline && c.input.stage_timeline.length) {
      decompPanel = '<div class="mini-panel span2"><div class="mini-title"><span class="dot" style="background:var(--purple)"></span>阶段时间轴（拆解摘要）' +
        (c.decomposition ? '<span class="badge badge-sm badge-purple" style="margin-left:auto">含真实 mp4 拆解 ' + (c.decomposition.n_frames || '') + ' 帧</span>' : '') + '</div>' +
        '<div class="tl-items">' + ['S1', 'S2', 'S3', 'S4'].map(function (sg) {
          var t = c.input.stage_timeline.filter(function (x) { return x.stage === sg; })[0];
          if (!t) return '';
          return '<div class="tl-item" style="--sc:' + STAGE_COL[sg] + '"><div class="tl-h"><span class="tl-stage">' + sg + '</span><span class="tl-time">' + U.num(t.start, 1) + 's–' + U.num(t.end, 1) + 's</span></div>' +
            '<div class="tl-name">' + U.esc(STAGE_NAME[sg]) + '</div><div class="tl-text">' + U.esc(t.text || '') + '</div></div>';
        }).join('') + '</div></div>';
    }
    var featPanel = '';
    if (c && c.input && (c.input.text_features || c.input.visual_features)) {
      var tf = c.input.text_features || {}, vf = c.input.visual_features || {};
      var keys = [['hook_type', '钩子类型'], ['hook_strength', '钩子强度'], ['proof_strength', '证明强度'], ['mechanism_strength', '机制强度'], ['cta_strength', 'CTA 强度'], ['first3s_visual', '前3秒画面'], ['product_visibility', '产品可见度'], ['demo_presence', '演示'], ['face_presence', '真人出镜'], ['scene', '场景']];
      featPanel = '<div class="mini-panel span2"><div class="mini-title"><span class="dot" style="background:var(--yellow)"></span>文本 / 画面语义特征</div><div class="kv">' +
        keys.map(function (k) {
          var v = tf[k[0]] != null ? tf[k[0]] : vf[k[0]];
          if (v == null) return '';
          var val = (v && typeof v === 'object') ? v.value : v;
          return '<div class="kv-row"><span class="k">' + k[1] + '</span><span class="v">' + U.esc(val) + '</span></div>';
        }).join('') + '</div></div>';
    }

    var advicePanel = '';
    if (c && c.advice && c.advice.items && c.advice.items.length) {
      var items = c.advice.items.slice().sort(function (a, b) { return (a.priority || 'P2').localeCompare(b.priority || 'P2'); });
      advicePanel = '<div class="mini-panel span2"><div class="mini-title"><span class="dot" style="background:var(--orange)"></span>类内建议（' + items.length + ' 条 · 摘要）</div>' +
        items.map(function (a) {
          var pr = a.priority || 'P2';
          return '<article class="advice-card ' + pr.toLowerCase() + '" style="margin-bottom:8px"><div class="advice-head"><span class="pri pri-' + pr + '">' + pr + '</span>' +
            '<span class="advice-cat">' + U.esc(a.category || '') + '</span><span class="advice-stage">' + U.esc(a.timeline_hint || '') + '</span></div>' +
            '<div class="advice-issue">' + U.esc(a.issue || '') + '</div>' +
            '<div class="advice-sug">' + U.esc(a.suggestion || '') + '</div>' +
            (a.rewrite_example ? '<div class="advice-rewrite"><b>改写</b>' + U.esc(a.rewrite_example) + '</div>' : '') + '</article>';
        }).join('') + '</div>';
    } else if (hasCase) {
      advicePanel = '';
    }

    var notes = !hasCase ? '<div class="mini-panel span2"><div class="note warn">' + LF.icon('info', 14) + ' 该样本未内置完整拆解/建议；当前展示维度分、指标百分位与内容因子。完整端到端样例见 43 / 47 / 53 / 31 / 15，或到「视频分析」提交新输入。</div></div>' : '';

    return head + '<!--HEAD-END-->' +
      '<div class="tabs-mini" role="tablist" style="margin-top:14px">' +
      '<button class="active" type="button" data-dtab="overview">概览</button>' +
      '<button type="button" data-dtab="dims">维度与指标</button>' +
      '<button type="button" data-dtab="features">特征与拆解</button>' +
      '<button type="button" data-dtab="advice">建议</button>' +
      '</div>' +
      '<div data-dpane="overview"><div class="result-grid" style="gap:10px">' + overview + dimsPanel.replace('span2', '') + '</div></div>' +
      '<div data-dpane="dims" style="display:none"><div class="result-grid" style="gap:10px">' + dimsPanel + indPanel + contentPanel + '</div></div>' +
      '<div data-dpane="features" style="display:none"><div class="result-grid" style="gap:10px">' + (decompPanel || '') + (featPanel || '') + (decompPanel || featPanel ? '' : '<div class="mini-panel span2"><div class="empty compact"><p>该样本无内置特征/拆解明细。</p></div></div>') + '</div></div>' +
      '<div data-dpane="advice" style="display:none"><div class="result-grid" style="gap:10px">' + (advicePanel || '<div class="mini-panel span2"><div class="empty compact"><p>该样本未内置建议明细。精选样例 43/47/53/31/15 提供完整 P0-P2 建议。</p></div></div>') + notes + '</div></div>';
  }

  function openDrawer(s, opts) {
    var c = caseOf(s.fid);
    var tier = dispTier(s);
    LF.drawer.open({
      title: '案例 #' + s.fid,
      head: '<div class="flex gap12 items-center" style="min-width:0">' + drawerHTML(s).split('<!--HEAD-END-->')[0] + '</div>',
      body: drawerHTML(s).split('<!--HEAD-END-->')[1],
      foot: (c && c.report_md ? '<button class="btn" type="button" data-act="report">' + LF.icon('file', 14) + '报告预览</button>' : '') +
        '<button class="btn" type="button" data-act="analyze">' + LF.icon('analyze', 14) + '在视频分析中打开</button>' +
        '<button class="btn btn-primary" type="button" data-close="1">关闭</button>',
      onMount: function (drawer, close) {
        drawer.querySelectorAll('[data-dtab]').forEach(function (b) {
          b.addEventListener('click', function () {
            drawer.querySelectorAll('[data-dtab]').forEach(function (x) { x.classList.toggle('active', x === b); });
            drawer.querySelectorAll('[data-dpane]').forEach(function (p) { p.style.display = p.getAttribute('data-dpane') === b.getAttribute('data-dtab') ? '' : 'none'; });
          });
        });
        var repBtn = drawer.querySelector('[data-act="report"]');
        if (repBtn) repBtn.addEventListener('click', function () {
          LF.modal.open({
            title: '诊断报告预览 · #' + s.fid, sub: '来自 skill examples/outputs_v2 冻结产物', icon: 'file', width: 820,
            body: '<div class="report-preview">' + U.md(c.report_md) + '</div>',
            footer: '<button class="btn btn-primary" type="button" data-close="1">关闭</button>'
          });
        });
        drawer.querySelector('[data-act="analyze"]').addEventListener('click', function () {
          location.hash = '#/analyze?sample=' + s.fid;
        });
      }
    });
    if (opts && opts.openTab) {
      setTimeout(function () {
        var b = document.querySelector('.drawer [data-dtab="' + opts.openTab + '"]');
        if (b) b.click();
      }, 30);
    }
  }

  function bind(ctx) {
    var el = ctx.el;
    function refreshTable() {
      var rows = sortRows(filtered());
      var wrap = el.querySelector('#tableWrap');
      if (!wrap) return;
      wrap.innerHTML = tableHTML(rows);
      bindTable();
      var cnt = el.querySelector('#fcount');
      if (cnt) cnt.textContent = '筛选结果 ' + rows.length + ' / ' + data().length;
    }
    function bindTable() {
      el.querySelectorAll('#caseTable th.sortable').forEach(function (th) {
        th.addEventListener('click', function () {
          var k = th.getAttribute('data-k');
          if (state.sortKey === k) state.sortDir = -state.sortDir; else { state.sortKey = k; state.sortDir = 1; }
          refreshTable();
        });
      });
      el.querySelectorAll('#caseTable tbody tr').forEach(function (tr) {
        function open() {
          var s = data().filter(function (x) { return String(x.fid) === tr.getAttribute('data-fid'); })[0];
          if (s) openDrawer(s);
        }
        tr.addEventListener('click', open);
        tr.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } });
      });
    }
    // filters
    el.querySelectorAll('[data-filter]').forEach(function (b) {
      b.addEventListener('click', function () {
        var key = b.getAttribute('data-filter'), val = b.getAttribute('data-val');
        state[key][val] = !state[key][val];
        b.classList.toggle('active', !!state[key][val]);
        refreshTable();
      });
    });
    var search = el.querySelector('#q');
    if (search) {
      search.addEventListener('input', U.debounce(function () { state.q = search.value; refreshTable(); }, 160));
    }
    var validSwitch = el.querySelector('#validOnly');
    if (validSwitch) validSwitch.addEventListener('change', function () { state.validOnly = validSwitch.checked; refreshTable(); });
    var reset = el.querySelector('#resetFilters');
    if (reset) reset.addEventListener('click', function () {
      state.q = ''; state.batch = {}; state.arch = {}; state.intent = {}; state.tier = {}; state.validOnly = false;
      el.querySelectorAll('[data-filter]').forEach(function (b) { b.classList.remove('active'); });
      if (search) search.value = '';
      if (validSwitch) validSwitch.checked = false;
      refreshTable();
    });
    var exportBtn = el.querySelector('#exportCsv');
    if (exportBtn) exportBtn.addEventListener('click', function () {
      var rows = sortRows(filtered());
      var header = ['fid', 'batch', 'archetype', 'intent', 'y_share', 'DEI', 'DEI_global', 'tier', 'coverage', 'valid', 'duration_s', 'v1'];
      var lines = [header.join(',')].concat(rows.map(function (s) {
        return [s.fid, s.batch, s.archetype, intentFamily(s), s.y == null ? '' : s.y, s.dei == null ? '' : s.dei, s.dei_global == null ? '' : s.dei_global, tierOf(s), s.coverage == null ? '' : s.coverage, s.valid ? 1 : 0, s.duration_s == null ? '' : s.duration_s, s.v1 == null ? '' : s.v1].join(',');
      }));
      var ok = U.download('LIVEFLOW_cases_' + U.dateLabel() + '.csv', '\ufeff' + lines.join('\n'), 'text/csv;charset=utf-8');
      LF.toast(ok ? { type: 'ok', msg: '已导出 ' + rows.length + ' 条案例 CSV' } : { type: 'err', msg: '导出失败' });
    });
    refreshTable();
  }

  function render(ctx) {
    var samples = data();
    var counts = { batch: {}, arch: {}, intent: {}, tier: {} };
    samples.forEach(function (s) {
      counts.batch[s.batch] = (counts.batch[s.batch] || 0) + 1;
      counts.arch[s.archetype] = (counts.arch[s.archetype] || 0) + 1;
      counts.intent[intentFamily(s)] = (counts.intent[intentFamily(s)] || 0) + 1;
      counts.tier[tierOf(s)] = (counts.tier[tierOf(s)] || 0) + 1;
    });
    var names = model().arch_names || {};
    var batches = ['A', 'B', 'C', 'D', 'E'];
    var archs = ['K1', 'K2', 'K3', 'K4', 'K5', 'K6'];
    var tiers = ['S', 'A', 'B', 'C', 'D'];
    var colors = { K1: '#FF7A45', K2: '#35E0D0', K3: '#5B8CFF', K4: '#B388FF', K5: '#FFC94D', K6: '#FF6FA5', A: '#35E0D0', B: '#5B8CFF', C: '#8CA0C0', S: '#FF7A45', D: '#B388FF' };

    ctx.el.innerHTML = '<div class="page" data-page="cases">' +
      '<div class="page-head"><div><div class="kicker">CASE LIBRARY · 案例库</div>' +
      '<h1 class="page-title">案例库 <span class="badge badge-cyan">' + samples.length + ' 条真实样本</span> <span class="badge">5 批次</span></h1>' +
      '<div class="page-sub">按批次 / 内容形态 / 导流意图 / DEI 分档筛选与排序；点击行打开详情抽屉，查看维度分、I1–I9、真实 Y、数据等级与来源口径。</div></div>' +
      '<div class="page-actions"><button class="btn" type="button" id="exportCsv">' + LF.icon('download', 15) + '导出筛选 CSV</button>' +
      '<a class="btn btn-primary" href="#/analyze">' + LF.icon('play', 15) + '开始分析</a></div></div>' +

      '<section class="panel" style="margin-bottom:14px"><div class="panel-head"><div><div class="panel-title"><span class="ico">' + LF.icon('filter', 15) + '</span>筛选器</div>' +
      '<div class="panel-sub">点击多选 / 再次点击取消；表格可点表头排序；筛选实时生效</div></div>' +
      '<span class="small faint" id="fcount">筛选结果 ' + samples.length + ' / ' + samples.length + '</span></div>' +
      '<div class="stack" style="gap:9px">' +
      '<div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap"><span class="lbl" style="width:56px;color:var(--faint)">搜索</span>' +
      '<input class="input input-sm" id="q" style="width:220px" placeholder="fid / 品牌 / 内容形态，如 43">' +
      '<label class="switch" style="margin-left:8px"><input type="checkbox" id="validOnly"><span class="track"></span>仅有效 DEI</label>' +
      '<button class="btn btn-sm btn-ghost" type="button" id="resetFilters" style="margin-left:auto">' + LF.icon('refresh', 13) + '重置</button></div>' +
      chipsHTML('batch', '批次', batches.map(function (b) { return { v: b, t: b + ' 批', n: counts.batch[b] || 0, dot: colors.A }; })) +
      chipsHTML('arch', '内容形态', archs.map(function (k) { return { v: k, t: k + ' ' + (names[k] || ''), n: counts.arch[k] || 0, dot: colors[k] }; })) +
      chipsHTML('intent', '导流意图', ['A', 'B', 'C'].map(function (k) {
        var map = { A: 'A 强进房', B: 'B 弱进房', C: 'C 无意图' };
        return { v: k, t: map[k], n: counts.intent[k] || 0, dot: colors[k] };
      })) +
      chipsHTML('tier', 'DEI 分档', tiers.map(function (t) { return { v: t, t: t + ' 档', n: counts.tier[t] || 0, dot: colors[t] }; })) +
      '</div></section>' +

      '<section class="panel panel-tight"><div id="tableWrap"></div></section>' +

      '<div class="grid grid-2" style="margin-top:14px">' +
      '<div class="note">' + LF.icon('info', 14) + ' <b>数据等级</b>：L1（17 条）为视频引流占比主目标；L2/L3 为弱标签；aux 辅助；excluded 排除。分档与 DEI 只作诊断排序，不做点预测。</div>' +
      '<div class="note warn">' + LF.icon('alert', 14) + ' <b>口径提醒</b>：B 批多数实为平台穿透率、D 批 35–42 为付费/feed 占比，二者都不是「视频XX%」导流目标，已在审计中修正。</div>' +
      '</div></div>';

    bind(ctx);
    var p = ctx.params || {};
    if (p.fid) {
      var s = data().filter(function (x) { return String(x.fid) === String(p.fid); })[0];
      if (s) openDrawer(s, { openTab: p.tab || '' });
    }
  }

  LF.pages.cases = { render: render };
})();
