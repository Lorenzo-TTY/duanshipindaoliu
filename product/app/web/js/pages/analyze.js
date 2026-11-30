/* LIVEFLOW Quant Studio · 视频分析 (analyze) — v1.1 multi-layer result workspace L1-L6 */
(function () {
  'use strict';
  var LF = window.LF;
  var U = LF.util;
  var IA = LF.interactions;
  var DIM_KEYS = ['share', 'efficiency', 'scale_capacity', 'traffic_ability'];
  var DIM_CODE = { share: 'D-A', efficiency: 'D-B', scale_capacity: 'D-C', traffic_ability: 'D-D' };
  var DIM_COL = { share: 'var(--cyan)', efficiency: 'var(--blue)', scale_capacity: 'var(--purple)', traffic_ability: 'var(--yellow)' };
  var DIM_NAME = { share: '导流份额', efficiency: '引流效率', scale_capacity: '规模与承接', traffic_ability: '流量能力' };
  var STAGE_NAME = { S1: '钩子/开场', S2: '产品介绍', S3: '机制/证明', S4: '行动引导' };
  var STAGE_COL = { S1: 'var(--cyan)', S2: 'var(--blue)', S3: 'var(--purple)', S4: 'var(--orange)' };
  var SECTIONS = [['l1', 'L1 总览', '一句话结论'], ['l2', 'L2 诊断', '维度与指标'], ['l3', 'L3 时间轴', '视频拆解'], ['l4', 'L4 建议', '怎么改'], ['l5', 'L5 技术细节', '口径权重'], ['l6', 'L6 追问', '继续问 AI']];
  var ws = { result: null, advice: [], selected: {}, advFilter: 'all', stageFilter: 'all', chat: [], chatPending: false, playing: false, time: 0, timer: null };

  function model() { return (LF.data && LF.data.model) || {}; }
  function thresholds() { return model().thresholds || { S: 67.04, A: 54.9, B: 46.02, C: 38.52 }; }
  function tierOf(s) { var t = thresholds(); if (s == null) return '—'; return s >= t.S ? 'S' : s >= t.A ? 'A' : s >= t.B ? 'B' : s >= t.C ? 'C' : 'D'; }
  function dimColor(id) { return id === 'D-A' ? 'var(--cyan)' : id === 'D-B' ? 'var(--blue)' : id === 'D-C' ? 'var(--purple)' : id === 'D-D' ? 'var(--yellow)' : 'var(--cyan)'; }
  function dimCode(id) { return DIM_CODE[id] || id; }
  function g(term, val, ctx, inner, cls) {
    return '<span class="glossable ' + (cls || '') + '" tabindex="0" data-gloss="' + U.esc(term) + '"' +
      (val != null && val !== '' ? ' data-gloss-val="' + U.esc(val) + '"' : '') + (ctx ? ' data-gloss-ctx="' + U.esc(ctx) + '"' : '') + '>' +
      (inner || U.esc(term)) + '<span class="gloss-mark">?</span></span>';
  }

  /* ---------------- normalize (tolerant of backend shapes) ---------------- */
  function nArch(a) {
    if (!a) return { primary: '—', label: '未分类', confidence: null, mixed: 0, secondary: '', secondary_label: '', evidence: [] };
    if (typeof a === 'string') return { primary: a, label: (model().arch_names || {})[a] || a, confidence: null, mixed: 0, secondary: '', secondary_label: '', evidence: [] };
    var p = String(a.primary || a.id || a.class || '—').slice(0, 2);
    return { primary: p, label: a.label || a.primary_label || (model().arch_names || {})[p] || p, confidence: a.confidence != null ? a.confidence : a.prob, mixed: a.mixed || (a.secondary ? 1 : 0), secondary: a.secondary || '', secondary_label: a.secondary_label || '', scores: a.scores || {}, evidence: (a.evidence || []).map(function (e) { return typeof e === 'string' ? e : (e.text || (e.feature + ' ' + e.op + ' ' + e.expected)); }).slice(0, 5) };
  }
  function nIntent(it) {
    if (!it) return { primary: '—', label: '未判定', confidence: null, evidence: [] };
    var map = { A: 'A 强进房', B: 'B 弱进房', B1: 'B1 弱进房-挂车', B2: 'B2 弱进房-搜索橱窗', C: 'C 无导流意图' };
    if (typeof it === 'string') return { primary: it, label: map[it] || it, confidence: null, evidence: [] };
    var p = it.primary || it.id || it.family || '—';
    return { primary: p, label: it.label || it.intent_label || ('导流意图 ' + p), confidence: it.confidence != null ? it.confidence : null, evidence: (it.evidence || []).map(function (e) { return typeof e === 'string' ? e : (e.text || (e.feature + ' ' + e.op + ' ' + e.expected)); }).slice(0, 3) };
  }
  function nWeights(w) {
    if (!w || typeof w !== 'object') return null;
    function val(a, b) { return w[a] != null ? Number(w[a]) : (w[b] != null ? Number(w[b]) : null); }
    return { share: val('share', 'D-A'), efficiency: val('efficiency', 'D-B'), scale_capacity: val('scale_capacity', 'D-C'), traffic_ability: val('traffic_ability', 'D-D') };
  }
  function nDims(list) {
    if (!Array.isArray(list)) return [];
    return list.map(function (d) {
      var key = d.key || d.id || d.code || d.dimension;
      var id = (typeof key === 'string' && key.indexOf('D-') === 0) ? key : (DIM_CODE[key] || key);
      return { id: id, key: key, code: dimCode(id), name: d.name || DIM_NAME[key] || key, score: d.score != null ? Number(d.score) : (d.value != null ? Number(d.value) : null), weight: d.weight != null ? d.weight : d.prior_weight, source: d.source || 'blend', role: d.role || '' };
    });
  }
  function nInds(list) {
    if (!Array.isArray(list)) return [];
    return list.map(function (i) {
      var dim = i.dimension || i.dim;
      var dimId = (typeof dim === 'string' && dim.indexOf('D-') === 0) ? dim : (DIM_CODE[dim] || dim);
      return { id: i.id || i.indicator, name: i.name || '', dimension: dimId, value: i.value != null ? i.value : i.raw, score: i.score != null ? i.score : i.value, weight: i.weight != null ? i.weight : (i.weight_ahp != null ? i.weight_ahp : i.final), coverage_n: i.coverage_n != null ? i.coverage_n : i.n, source: i.source || '' };
    });
  }
  function nAdv(a) {
    if (!a) return { items: [], summary: {}, disclaimers: [] };
    if (Array.isArray(a)) return { items: a, summary: {}, disclaimers: [] };
    return { items: a.items || a.advice || a.suggestions || [], summary: a.summary || {}, disclaimers: a.disclaimers || [] };
  }
  function nDei(dei, fallbackTier) {
    if (dei == null) return null;
    if (typeof dei === 'number') return { score: dei, tier: fallbackTier || tierOf(dei), coverage: null };
    return { score: dei.score != null ? Number(dei.score) : (dei.dei != null ? Number(dei.dei) : null), tier: dei.tier || fallbackTier || tierOf(dei.score != null ? dei.score : dei.dei), coverage: dei.coverage != null ? dei.coverage : dei.dei_coverage, weights: nWeights(dei.weights), weights_global_prior: nWeights(dei.weights_global_prior), sensitivity: dei.sensitivity || null, global_prior_dei: dei.global_prior_dei, class_effect: dei.class_effect };
  }
  function caseToResult(c, source) {
    return {
      source: source || 'sample', fid: c.fid, dei: nDei(c.dei),
      calibers: { content: nDei(c.dei), measured: c.dei_measured != null ? nDei(c.dei_measured) : null },
      class: { archetype: nArch(c.class && c.class.archetype), intent: nIntent(c.class && c.class.intent), dual_label: (c.class && c.class.archetype && c.class.archetype.mixed) || 0, detected: (c.class && c.class.archetype && c.class.archetype.primary) || '' },
      dimensions: nDims(c.dimensions || []), indicators: nInds(c.indicators || []), content_factors: c.content_factors || [],
      advice: c.advice || { items: [], summary: {}, disclaimers: [] },
      timeline: (c.input && c.input.stage_timeline) || (c.decomposition && c.decomposition.stage_timeline) || [],
      segments: (c.input && c.input.segments) || [], decomposition: c.decomposition || null, report_md: c.report_md || '',
      confidence: c.confidence || null, flags: c.flags || [], metric_scope: c.metric_scope || null, input: c.input || null, raw: c, plain: c.plain || null, key_reasons: c.key_reasons || null
    };
  }
  function normalizeAnalyze(raw, fallbackCase) {
    var data = (raw && raw.data) ? raw.data : raw;
    if (!data || typeof data !== 'object') return fallbackCase ? caseToResult(fallbackCase, 'sample') : null;
    var content = nDei(data.dei_content || data.dei || data.DEI || data.v2 && data.v2.dei || data.score, data.tier || data.dei_tier);
    var measured = data.dei_measured != null ? nDei(data.dei_measured) : (data.basis === 'measured_only' && content ? content : null);
    var dei = (data.caliber === 'measured' && measured) ? measured : content;
    var c = {
      source: fallbackCase ? 'sample' : 'api', fid: data.fid || data.video_id || data.id || (fallbackCase && fallbackCase.fid) || '—',
      dei: dei, calibers: { content: content, measured: measured },
      class: {
        archetype: nArch((data.class && (data.class.archetype || data.class.class)) || data.archetype_model || data.archetype || data.classification),
        intent: nIntent((data.class && data.class.intent) || data.intent_model || data.intent || data.intent_family),
        detected: data.archetype_detected || '', dual_label: data.dual_label || 0
      },
      dimensions: nDims(data.dimensions || data.dims || (data.dei && data.dei.dimensions) || (data.v2 && data.v2.dimensions)),
      indicators: nInds(data.indicators || (data.dei && data.dei.indicators) || (data.v2 && data.v2.indicators)),
      content_factors: data.content_factors || [],
      advice: nAdv(data.advice || data.suggestions || data.recommendations),
      timeline: data.stage_timeline || (data.timeline && data.timeline.stage_timeline) || (data.input && data.input.stage_timeline) || (data.decomposition && data.decomposition.stage_timeline) || [],
      segments: (data.timeline && data.timeline.segments) || (data.input && data.input.segments) || data.segments || [],
      decomposition: data.decomposition || (data.timeline && data.timeline.shots ? data.timeline : null),
      report_md: data.report_md || (typeof data.report === 'string' ? data.report : ''),
      confidence: data.confidence || null, flags: data.flags || [], metric_scope: data.metric_scope || null,
      validation: data.validation || null, input: data.input || null, raw: data,
      plain: data.plain || null, key_reasons: data.key_reasons || null, benchmark: data.benchmark || null
    };
    if (fallbackCase) {
      if (!c.dimensions.length) c.dimensions = nDims(fallbackCase.dimensions || []);
      if (!c.indicators.length) c.indicators = nInds(fallbackCase.indicators || []);
      if (!c.timeline.length) c.timeline = (fallbackCase.input && fallbackCase.input.stage_timeline) || [];
      if (!c.advice.items.length) c.advice = fallbackCase.advice;
      if (!c.report_md) c.report_md = fallbackCase.report_md;
      if (!c.decomposition) c.decomposition = fallbackCase.decomposition;
      if (!c.content_factors.length) c.content_factors = fallbackCase.content_factors || [];
      if (!c.calibers.content && fallbackCase.dei) c.calibers.content = nDei(fallbackCase.dei);
      if (!c.dei) c.dei = c.calibers.content;
    }
    return c;
  }

  /* ---------------- offline heuristic ---------------- */
  function cnt(re, s) { var m = String(s || '').match(re); return m ? m.length : 0; }
  function guessClass(text, form) {
    var t = String(text || '');
    var sc = {
      K1: cnt(/送|到手|买一|赠|价格|元|折|福利|券|拍一发/g, t) * 1.2 + (form.hookType === '优惠稀缺前置' ? 1.5 : 0),
      K2: cnt(/对比|实测|效果|成分|遮瑕|持妆|提亮|秒/g, t) * 1.1 + (form.hasProof ? 2 : 0),
      K3: cnt(/怎么|步骤|教程|第一|第二|最后/g, t) * 1.3,
      K4: cnt(/剧情|老公|闺蜜|老板|吵架|反转/g, t) * 1.2,
      K5: cnt(/我|亲测|真实|自用|推荐|姐妹/g, t) * 0.9
    };
    var best = 'K1', bv = -1;
    Object.keys(sc).forEach(function (k) { if (sc[k] > bv) { bv = sc[k]; best = k; } });
    var intent = /直播间|进房|点关注|关注|预约|今晚|开播/.test(t) ? 'A' : /拍|下单|购物车|小黄车|链接|橱窗/.test(t) ? 'B' : 'C';
    return { K: best, intent: intent };
  }
  function offlineAnalyze(form) {
    var text = (form.transcript || '').slice(0, 4000);
    var F = {
      F1_hook: Math.min(100, Math.round(Number(form.hookStrength || 2) * 30 + cnt(/不是|竟然|居然|为什么|别再|多少|几分|对比/g, text) * 3)),
      F2_proof: form.hasProof ? 85 : cnt(/对比|实测|测试|成分|数据|效果|遮瑕|持妆|提亮/g, text) > 2 ? 70 : 45,
      F3_mechanism: Math.min(100, Math.round(Number(form.mechStrength || 2) * 22 + (cnt(/送|到手|买一|赠|券|优惠|价格|元|折|库存|限量/g, text) > 3 ? 18 : 0))),
      F4_visual: Math.min(100, Number(form.visualScore || 2) * 22),
      F5_structure: form.longText ? 78 : 62
    };
    var proxy = {
      share: Math.round(0.5 * F.F3_mechanism + 0.3 * F.F1_hook + 0.2 * F.F2_proof),
      efficiency: Math.round(0.45 * F.F2_proof + 0.3 * F.F4_visual + 0.25 * F.F5_structure),
      scale_capacity: Math.round(0.4 * F.F3_mechanism + 0.3 * F.F2_proof + 0.3 * F.F5_structure),
      traffic_ability: Math.round(0.45 * F.F1_hook + 0.35 * F.F4_visual + 0.2 * F.F5_structure)
    };
    var cls = guessClass(text, form);
    var row = (model().classes || []).filter(function (x) { return x.cls === cls.K && x.intent === cls.intent; })[0];
    var W = row && row.weights ? { share: row.weights[0], efficiency: row.weights[1], scale_capacity: row.weights[2], traffic_ability: row.weights[3] } : { share: 0.4025, efficiency: 0.267, scale_capacity: 0.2209, traffic_ability: 0.1096 };
    var sum = DIM_KEYS.reduce(function (a, k) { return a + W[k]; }, 0);
    var score = Math.round(DIM_KEYS.reduce(function (a, k) { return a + W[k] * proxy[k]; }, 0) / sum * 100) / 100;
    var tier = tierOf(score);
    var dur = Number(form.duration || 30);
    var dims = DIM_KEYS.map(function (k) { return { id: DIM_CODE[k], key: k, name: DIM_NAME[k], score: proxy[k], weight: W[k], source: 'proxy' }; });
    var inds = (model().indicators || []).map(function (ind) {
      var v = form.indicators && form.indicators[ind.id];
      return { id: ind.id, name: ind.name, dimension: DIM_CODE[ind.dim] || ind.dim, value: v != null ? v : null, score: v != null ? v : null, weight: ind.final, coverage_n: null, source: v != null ? 'user' : 'proxy' };
    });
    var segs = (form.transcript || '').split('\n').filter(Boolean);
    var timeline = [1, 2, 3, 4].map(function (i) {
      return { stage: 'S' + i, start: Math.round(dur * (i - 1) / 4 * 10) / 10, end: Math.round(dur * i / 4 * 10) / 10, text: i <= segs.length ? segs[i - 1] : (i === 1 ? text.slice(0, 40) : i === 4 ? '（CTA 段由文案尾部推断）' : '（未提供逐段文案，离线近似均分）') };
    });
    var names = model().arch_names || {};
    var il = { A: 'A 强进房', B: 'B 弱进房', C: 'C 无导流意图' };
    var hasInd = Object.keys(form.indicators || {}).length > 0;
    var result = {
      source: 'offline-approx', fid: '新输入',
      dei: { score: score, tier: tier, coverage: 1, weights: W, weights_global_prior: { share: 0.4025, efficiency: 0.267, scale_capacity: 0.2209, traffic_ability: 0.1096 }, sensitivity: null },
      calibers: { content: { score: score, tier: tier, coverage: 1 }, measured: hasInd ? { score: score, tier: tier, coverage: 1 } : null },
      class: { archetype: { primary: cls.K, label: names[cls.K] || cls.K, confidence: 0.72, mixed: 0, secondary: '', secondary_label: '', evidence: ['关键词规则判定（离线近似）', '钩子类型：' + (form.hookType || '未填')] }, intent: { primary: cls.intent, label: il[cls.intent], confidence: 0.7, evidence: ['CTA 关键词命中'] }, detected: cls.K, dual_label: 0 },
      dimensions: dims, indicators: inds,
      content_factors: Object.keys(F).map(function (k) { return { id: k, name: { F1_hook: '钩子力', F2_proof: '证明力', F3_mechanism: '机制力', F4_visual: '画面力', F5_structure: '结构力' }[k], score: F[k], available: true }; }),
      advice: { items: [], summary: {}, disclaimers: [] }, timeline: timeline, segments: [], decomposition: null,
      report_md: '# 导流短视频诊断报告（离线近似演示）\n\n> 前端离线近似算法生成，仅用于演示；正式评分请启动本地服务。\n\n## 结论\n\n- DEI 近似 ' + score.toFixed(2) + '（' + tier + ' 档）\n\n## 4 维\n\n' + DIM_KEYS.map(function (k) { return '- ' + DIM_CODE[k] + ' ' + DIM_NAME[k] + '：' + proxy[k].toFixed(1); }).join('\n') + '\n',
      confidence: { value: 0.55, label: 'low' }, flags: [{ code: 'OFFLINE_APPROX', severity: 'warn', message: '离线近似结果，不可作为正式评分。' }], metric_scope: null, validation: null,
      input: { duration_s: dur, stage_timeline: timeline, segments: [] }, raw: null
    };
    return result;
  }

  /* ---------------- shared html helpers ---------------- */
  function sectionNav(active) {
    return '<nav class="rw-nav" aria-label="结果分区导航">' + SECTIONS.map(function (s) {
      return '<button type="button" class="rw-nav-item ' + (active === s[0] ? 'active' : '') + '" data-section="' + s[0] + '"><b>' + s[1] + '</b><span>' + s[2] + '</span></button>';
    }).join('') + '</nav>';
  }
  function caliberTag(result) {
    var c = result.calibers || {};
    var hasM = c.measured && c.measured.score != null;
    var primary = hasM && result.dei && result.dei === c.measured ? 'measured' : 'content';
    return '<span class="caliber-pill ' + primary + '" data-gloss="' + (primary === 'measured' ? '实测校准' : '内容评估') + '" data-gloss-ctx="' +
      (primary === 'measured' ? '已加入直播间真实指标（I1–I9），只反映实测口径，更准但需要商家提供数据' : '只看视频内容本身（代理+类别先验），置信度较低；填入实测指标可切换为实测校准') + '">' +
      (primary === 'measured' ? '实测校准' : '内容评估 · 置信度较低') + '</span>' +
      (hasM ? '<span class="caliber-pill alt">另有实测口径 ' + U.num(c.measured.score, 2) + '</span>' : '');
  }
  function sourceBanner(r) {
    if (r.source === 'offline-approx') return '<div class="note warn" style="margin-bottom:12px">' + LF.icon('alert', 14) + ' <b>离线近似演示</b>：结果由前端规则生成，<b>不是</b>内置 skill pipeline 计算结果。启动本地服务后提交即返回真实 v1/v2 评分与建议。</div>';
    if (r.source === 'sample') return '<div class="note ok" style="margin-bottom:12px">' + LF.icon('database', 14) + ' 内置冻结样例结果（skill examples/outputs_v2）；与 /api 分析结果同源，可复现。</div>';
    return '';
  }

  /* ---------------- L1 ---------------- */
  function l1(result) {
    var dei = result.dei || {};
    var tier = dei.tier || 'B';
    var tp = IA.tierPlain(tier);
    var conclusion = (result.plain && result.plain.headline) ? result.plain.headline : IA.plainConclusion(result);
    var dims = (result.dimensions || []).filter(function (d) { return d.score != null; });
    var sorted = dims.slice().sort(function (a, b) { return a.score - b.score; });
    var adv = IA.buildAdvice(result);
    var reasons = [];
    if (result.key_reasons && result.key_reasons.length) {
      result.key_reasons.slice(0, 3).forEach(function (r, i) {
        reasons.push({ type: i === 0 ? 'good' : 'bad', title: r.title || r.id, text: (r.impact || '') + (r.evidence && r.evidence.summary ? ' ' + r.evidence.summary : ''), evidence: r.dimension_id || r.indicator_id || '' });
      });
    }
    if (reasons.length < 3 && sorted.length) {
      var strong = sorted[sorted.length - 1], weak = sorted[0];
      reasons = [
        { type: 'good', title: '优势：' + (IA.dimPlain(strong.id).name || strong.name), text: IA.dimValueWord(strong.id, strong.score) + '（' + strong.score.toFixed(1) + ' 分），可复用的部分。', evidence: strong.id + ' 得分 ' + strong.score.toFixed(1) },
        { type: 'bad', title: '最大漏点：' + (IA.dimPlain(weak.id).name || weak.name), text: IA.dimValueWord(weak.id, weak.score) + '（' + weak.score.toFixed(1) + ' 分），对 DEI 拖累最大。', evidence: '权重 ' + U.num(weak.weight, 3) },
        { type: 'action', title: '先改这一处：' + (adv[0] ? adv[0].category : '结构'), text: adv[0] ? adv[0].issue + ' → ' + adv[0].fix : '按 S1→S4 重排结构。', evidence: adv[0] ? adv[0].stageName + ' · ' + adv[0].priority : '结构建议' }
      ];
    }
    return '<section class="rw-sec" id="l1"><div class="rw-sec-head"><div class="rw-sec-title"><span class="rw-sec-no">L1</span>总览 <span class="badge badge-sm">商家视角</span></div>' +
      '<div class="rw-sec-actions">' + caliberTag(result) + '<button class="btn btn-sm" type="button" data-act="narrate">' + LF.icon('spark', 13) + 'DeepSeek 通俗解读</button></div></div>' +
      '<div class="l1-grid"><div class="panel l1-conclusion"><div class="l1-tier" style="--tc:' + tp.color + '"><span class="tier tier-lg tier-' + U.esc(tier) + '">' + U.esc(tier) + '</span><span class="l1-tier-name">' + U.esc(tp.name) + '</span><span class="l1-tier-desc">' + U.esc(tp.desc) + '</span></div>' +
      '<div class="l1-sentence">' + U.esc(conclusion) + '</div>' +
      '<div class="l1-sub">' + U.esc(result.class.archetype.primary + ' ' + result.class.archetype.label) + ' × ' + U.esc(result.class.intent.label) +
      (result.class.dual_label || (result.class.detected && result.class.detected !== result.class.archetype.primary) ? ' · <span class="badge badge-sm">系统识别：' + U.esc(result.class.detected || result.class.archetype.primary) + (result.class.dual_label ? '（含双标签）' : '') + '</span>' : '') +
      ' · 置信度 ' + (result.class.archetype.confidence != null ? Math.round(result.class.archetype.confidence * 100) + '%' : '—') + '</div>' +
      '<div class="tier-map">' + IA.tierMapHTML(tier) + '</div></div>' +
      '<div class="panel l1-gauge"><div class="mini-title"><span class="dot"></span>DEI 仪表 <span class="faint" style="font-size:9px">导流效果指数 · 0–100</span></div>' +
      '<div class="chart-canvas-wrap"><canvas id="chGauge" aria-label="DEI 导流效果指数仪表"></canvas></div>' +
      '<div class="l1-gauge-foot"><span>类内条件化 DEI</span><b>' + (dei.score != null ? Number(dei.score).toFixed(2) : '—') + '</b><span class="faint">全局权重版 ' + U.num(dei.global_prior_dei, 2) + '</span></div></div>' +
      '<div class="l1-reasons">' + reasons.map(function (r) {
        return '<div class="reason-card ' + r.type + '"><div class="reason-ico">' + LF.icon(r.type === 'good' ? 'check' : r.type === 'bad' ? 'alert' : 'zap', 16) + '</div><div><div class="reason-t">' + U.esc(r.title) + '</div><div class="reason-x">' + U.esc(r.text) + '</div><div class="reason-e mono">' + U.esc(r.evidence) + '</div></div></div>';
      }).join('') + '</div></div>' +
      '<div class="l1-bench">' + benchHTML(result) + '</div></section>';
  }
  function benchHTML(result) {
    var bm = (result.benchmark && result.benchmark.dims_median) ? null : IA.benchmark(result);
    var dims = result.dimensions || [];
    var keys = DIM_KEYS;
    var label = bm ? bm.label : ((result.benchmark && result.benchmark.cohort) || '同类基准');
    var rows = dims.map(function (d, i) {
      var k = d.key || keys[i];
      var mean = (result.benchmark && result.benchmark.dims_median && (result.benchmark.dims_median[d.id] != null ? result.benchmark.dims_median[d.id] : result.benchmark.dims_median[k])) || (bm && bm.dims[k]);
      var cur = d.score;
      var diff = cur != null && mean != null ? cur - mean : null;
      return '<div class="bench-row"><span class="bench-lab">' + U.esc(IA.dimPlain(d.id).name || d.name) + '</span>' +
        '<span class="bench-bars"><span class="bench-bar mine" style="width:' + U.clamp(cur || 0, 0, 100) + '%;--bc:' + dimColor(d.id) + '"></span><span class="bench-bar mean" style="width:' + U.clamp(mean || 0, 0, 100) + '%"></span></span>' +
        '<span class="bench-val ' + (diff == null ? '' : diff >= 0 ? 'green' : 'orange') + '">' + (cur == null ? '—' : cur.toFixed(1)) + '<small>' + (diff == null ? '' : (diff >= 0 ? '+' : '') + diff.toFixed(1)) + '</small></span></div>';
    }).join('');
    return '<div class="mini-panel" style="padding:12px 14px"><div class="mini-title"><span class="dot" style="background:var(--blue)"></span>同类基准对照 <span class="badge badge-sm" style="margin-left:auto">' + U.esc(label) + '</span></div>' +
      '<div class="bench-legend"><span><i class="mine"></i>本视频</span><span><i class="mean"></i>同类均值</span></div>' + rows + '<div class="chart-note">同类 = 内置样本中相同内容形态的均值，不是行业大盘。</div></div>';
  }

  /* ---------------- L2 ---------------- */
  function l2(result) {
    var dims = result.dimensions || [];
    var inds = result.indicators || [];
    var dimRows = dims.map(function (d) {
      return '<div class="diag-dim"><div class="diag-dim-head">' + g(d.name || IA.dimPlain(d.id).name, d.score != null ? d.score.toFixed(1) + ' 分' : '—', IA.dimValueWord(d.id, d.score), '<b>' + U.esc(dimCode(d.id)) + '</b> ' + U.esc(IA.dimPlain(d.id).name || d.name), 'diag-dim-name') +
        '<span class="mono">' + U.num(d.score, 1) + '</span></div><div class="bar-track"><span class="bar-fill" style="width:' + U.clamp(d.score || 0, 0, 100) + '%;--bc:' + dimColor(d.id) + '"></span></div>' +
        '<div class="diag-dim-foot"><span>' + U.esc(IA.dimPlain(d.id).plain) + '</span><span>权重 ' + U.num(d.weight, 3) + '</span></div></div>';
    }).join('');
    var indRows = inds.map(function (i) {
      var v = i.score != null ? i.score : i.value;
      var ctx = v == null ? '本视频缺少实测，使用内容代理' : v >= 70 ? '高于多数同类视频' : v >= 50 ? '处于中位水平' : '低于同类中位，有优化空间';
      return '<div class="diag-ind" data-gloss="' + U.esc(i.id) + '" data-gloss-val="' + (v == null ? '—' : U.num(v, 1)) + '" data-gloss-ctx="' + U.esc(ctx) + '" tabindex="0">' +
        '<span class="mono diag-ind-id">' + U.esc(i.id) + '</span><span class="diag-ind-name">' + U.esc(i.name) + '</span>' +
        '<span class="bar-track"><span class="bar-fill" style="width:' + U.clamp(v || 0, 0, 100) + '%;--bc:' + dimColor(i.dimension) + '"></span></span>' +
        '<span class="mono diag-ind-val">' + (v == null ? '—' : U.num(v, 1)) + '</span>' + (i.value != null ? '<span class="source-tag measured">实测</span>' : '<span class="source-tag proxy">代理</span>') + '</div>';
    }).join('');
    return '<section class="rw-sec" id="l2"><div class="rw-sec-head"><div class="rw-sec-title"><span class="rw-sec-no">L2</span>诊断 <span class="badge badge-sm">维度 × 指标</span></div>' +
      '<div class="rw-sec-actions"><span class="seg" id="diagSeg"><button type="button" class="active" data-diag="dim">维度视图</button><button type="button" data-diag="ind">指标明细</button></span></div></div>' +
      '<div class="l2-grid"><div class="panel"><div class="mini-title"><span class="dot"></span>4 维雷达 <span class="faint" style="font-size:9px">悬停术语看通俗解释</span></div>' +
      '<div class="chart-canvas-wrap"><canvas id="chRadar" aria-label="4 维雷达"></canvas></div>' +
      '<div class="legend" style="justify-content:space-between">' + LF.charts.radarLegend(['D-A 份额', 'D-B 效率', 'D-C 规模承接', 'D-D 流量'], dims.map(function (d) { return d.score; }), ['#35E0D0', '#5B8CFF', '#B388FF', '#FFC94D']) + '</div></div>' +
      '<div class="panel"><div class="diag-view" data-view="dim"><div class="mini-title"><span class="dot" style="background:var(--blue)"></span>维度分（点击 ? 看解释）</div>' + dimRows + '</div>' +
      '<div class="diag-view" data-view="ind" style="display:none"><div class="mini-title"><span class="dot" style="background:var(--purple)"></span>I1–I9 指标明细（百分位 / 权重）</div>' + indRows + '<div class="chart-note">指标为批次内百分位；空值=缺实测，以内容代理参与维度计算。</div></div></div></div>' +
      '<div class="l2-factors">' + (result.content_factors || []).map(function (f) {
        return '<div class="mini-panel factor-mini"><div class="lbl">' + U.esc(f.name || f.id) + '</div><div class="mono factor-val">' + U.num(f.score, 1) + '</div><div class="bar-track"><span class="bar-fill" style="width:' + U.clamp(f.score || 0, 0, 100) + '%;--bc:var(--green)"></span></div></div>';
      }).join('') + '</div>' +
      '<details class="rw-details" style="margin-top:10px"><summary class="rw-details-sum">表格视图（无障碍 fallback）<span class="rw-details-hint">维度分 / 指标分 / 权重 · 键盘可读</span></summary><div class="rw-details-body">' +
      '<div class="scroll-x"><table class="data" style="min-width:520px"><caption class="visually-hidden">4 维得分与权重</caption><thead><tr><th>维度</th><th>得分</th><th>类内权重</th><th>数据来源</th></tr></thead><tbody>' +
      dims.map(function (d) { return '<tr><td>' + U.esc(dimCode(d.id) + ' ' + (d.name || '')) + '</td><td class="num">' + U.num(d.score, 1) + '</td><td class="num">' + U.num(d.weight, 3) + '</td><td>' + U.esc(d.source || '—') + '</td></tr>'; }).join('') +
      '</tbody></table></div><div class="scroll-x" style="margin-top:8px"><table class="data" style="min-width:520px"><caption class="visually-hidden">I1–I9 指标得分与权重</caption><thead><tr><th>指标</th><th>名称</th><th>得分</th><th>权重</th></tr></thead><tbody>' +
      inds.map(function (i) { return '<tr><td>' + U.esc(i.id) + '</td><td>' + U.esc(i.name || '') + '</td><td class="num">' + U.num(i.score != null ? i.score : i.value, 1) + '</td><td class="num">' + U.num(i.weight, 3) + '</td></tr>'; }).join('') +
      '</tbody></table></div></div></details></section>';
  }

  /* ---------------- L3 ---------------- */
  function stageAt(tl, t) { var hit = 'S1'; (tl || []).forEach(function (x) { if (x && t >= x.start) hit = x.stage; }); return hit; }
  function framesOf(result) {
    var frames = [];
    var d = result.decomposition;
    if (d && d.shots && d.shots.length) {
      d.shots.slice(0, 12).forEach(function (s, i) {
        frames.push({ t: s.start || 0, img: 'assets/cases/' + result.fid + '/shot_' + (s.index || i + 1) + '.jpg', label: '镜头 ' + (s.index || i + 1) });
      });
    }
    if (!frames.length) {
      ['S1', 'S2', 'S3', 'S4'].forEach(function (sg, i) {
        var t = (result.timeline || []).filter(function (x) { return x && x.stage === sg; })[0];
        if (t) frames.push({ t: t.start || 0, img: 'assets/cases/' + result.fid + '/tl' + (i + 1) + '.jpg', label: STAGE_NAME[sg] });
      });
    }
    if (!frames.length) frames.push({ t: 0, img: 'assets/brand/empty-analysis.svg', label: '无关键帧' });
    return frames.sort(function (a, b) { return a.t - b.t; });
  }
  function durOf(result) {
    if (result.input && result.input.duration_s) return Number(result.input.duration_s);
    if (result.decomposition && result.decomposition.duration_s) return Number(result.decomposition.duration_s);
    var end = 0; (result.timeline || []).forEach(function (x) { if (x && x.end > end) end = x.end; });
    return end || 30;
  }
  function l3(result) {
    var frames = framesOf(result), dur = durOf(result), tl = result.timeline || [];
    var stageStrip = ['S1', 'S2', 'S3', 'S4'].map(function (sg) {
      var t = tl.filter(function (x) { return x && x.stage === sg; })[0];
      if (!t) return '<div class="stage-tab empty"><b>' + sg + '</b><span>' + STAGE_NAME[sg] + '</span><em>无分段</em></div>';
      return '<button type="button" class="stage-tab" data-seek="' + t.start + '" data-stage="' + sg + '" style="--sc:' + STAGE_COL[sg] + '"><b>' + sg + '</b><span>' + STAGE_NAME[sg] + '</span><em>' + U.num(t.start, 1) + '–' + U.num(t.end, 1) + 's</em></button>';
    }).join('');
    var shotStrip = frames.map(function (f, i) {
      return '<button type="button" class="shot-thumb" data-seek="' + f.t + '" data-idx="' + i + '" title="' + U.esc(f.label + ' @ ' + U.num(f.t, 1) + 's') + '"><img src="' + U.esc(f.img) + '" alt="" loading="lazy"><span>' + U.num(f.t, 1) + 's</span></button>';
    }).join('');
    return '<section class="rw-sec" id="l3"><div class="rw-sec-head"><div class="rw-sec-title"><span class="rw-sec-no">L3</span>时间轴拆解 <span class="badge badge-sm">原视频 / 关键帧</span></div>' +
      '<span class="badge badge-sm">' + (result.decomposition ? '真实 mp4 拆解 · ' + (result.decomposition.n_frames || '—') + ' 帧 / ' + (result.decomposition.n_shots || '—') + ' 镜头' : '内置关键帧') + '</span></div>' +
      '<div class="l3-grid"><div class="player-wrap"><div class="player-frame"><img id="playerImg" src="' + U.esc(frames[0].img) + '" alt="当前关键帧">' +
      '<button class="player-big" type="button" id="playerToggle" aria-label="播放/暂停">' + LF.icon('play', 26) + '</button>' +
      '<div class="player-time mono"><span id="curTime">0.0</span> / ' + U.num(dur, 1) + 's</div><div class="player-stage" id="playerStage">' + U.esc(STAGE_NAME[stageAt(tl, 0)]) + '</div></div>' +
      '<div class="player-controls"><button class="icon-btn" type="button" id="playerToggle2" aria-label="播放/暂停">' + LF.icon('play', 16) + '</button>' +
      '<input type="range" class="seek" id="playerSeek" min="0" max="' + Math.round(dur * 10) / 10 + '" step="0.1" value="0" aria-label="播放进度">' +
      '<span class="mono small" id="curTime2">0.0s</span></div><div class="shot-track">' + shotStrip + '</div>' +
      '<div class="chart-note">' + (result.decomposition ? '关键帧来自真实 mp4（ffmpeg 场景检测）；点击关键帧/阶段联动跳转。' : '播放器为关键帧序列，用于快速定位阶段，不含音轨。') + '</div></div>' +
      '<div class="l3-info"><div class="stage-tabs">' + stageStrip + '</div><div class="stage-detail" id="stageDetail"></div></div></div></section>';
  }

  /* ---------------- L4 ---------------- */
  function adviceCard(a) {
    var pr = (a.priority || 'P2').toLowerCase();
    return '<article class="advice2 ' + pr + '" data-aid="' + U.esc(a.id) + '" data-priority="' + U.esc(a.priority) + '" data-stage="' + U.esc(a.stage) + '">' +
      '<div class="advice2-head"><label class="advice-check"><input type="checkbox" data-check="' + U.esc(a.id) + '" aria-label="加入改造清单"><span></span></label>' +
      '<span class="pri pri-' + U.esc(a.priority) + '">' + U.esc(a.priority) + '</span><span class="advice-cat">' + U.esc(a.category) + '</span>' +
      '<span class="advice-stage">' + U.esc(a.stageName) + '</span><span class="advice-eff">' + U.esc(a.confidence) + '</span>' +
      '<button class="icon-btn sm" type="button" data-expand aria-label="展开/收起">' + LF.icon('arrowRight', 14) + '</button></div>' +
      '<div class="advice2-title">' + U.esc(a.issue) + '</div><div class="advice2-brief"><b>怎么改：</b>' + U.esc(a.fix) + '</div>' +
      '<div class="advice2-more"><div class="advice2-block"><b>依据</b><span>' + U.esc(a.evidence) + '</span></div>' +
      (a.before ? '<div class="advice2-ab"><div class="ab before"><b>改前</b><span>' + U.esc(a.before) + '</span></div><div class="ab after"><b>改后</b><span>' + U.esc(a.after || '') + '</span></div></div>' : '') +
      '<div class="advice2-block"><b>为什么有效</b><span>' + U.esc(a.why) + '</span></div>' +
      '<div class="advice2-foot"><span>' + LF.icon('activity', 12) + '预计影响：' + U.esc(a.impact) + '</span><span class="mono">参考案例 #' + U.esc(a.refCase) + '</span>' +
      '<button class="btn btn-sm" type="button" data-refcase="' + U.esc(a.refCase) + '">看参考案例</button></div></div></article>';
  }
  function l4(result) {
    ws.advice = IA.buildAdvice(result);
    return '<section class="rw-sec" id="l4"><div class="rw-sec-head"><div class="rw-sec-title"><span class="rw-sec-no">L4</span>优化建议 <span class="badge badge-sm">' + ws.advice.length + ' 条 · 可勾选生成改写草稿</span></div>' +
      '<div class="rw-sec-actions"><span class="seg" id="advSeg"><button type="button" class="active" data-adv="all">全部</button><button type="button" data-adv="P0">P0</button><button type="button" data-adv="P1">P1</button><button type="button" data-adv="P2">P2</button></span>' +
      '<span class="seg" id="stageSeg"><button type="button" class="active" data-stage="all">全部阶段</button><button type="button" data-stage="S1">钩子</button><button type="button" data-stage="S2">产品</button><button type="button" data-stage="S3">机制</button><button type="button" data-stage="S4">引导</button></span></div></div>' +
      '<div class="advice2-list" id="adviceList">' + ws.advice.map(adviceCard).join('') + '</div>' +
      '<div class="advice-toolbar"><span class="small muted">已选 <b class="cyan" id="selCount">0</b> 条 · 先做 P0</span>' +
      '<div class="flex gap8"><button class="btn btn-sm" type="button" data-act="selectP0">勾选全部 P0</button><button class="btn btn-sm btn-ghost" type="button" data-act="clearSel">清空勾选</button>' +
      '<button class="btn btn-sm btn-primary" type="button" data-act="draft">' + LF.icon('edit', 13) + '生成改写草稿</button></div></div></section>';
  }

  /* ---------------- L5 ---------------- */
  function l5(result) {
    var dei = result.dei || {}, w = dei.weights || {}, gw = dei.weights_global_prior || { share: 0.4025, efficiency: 0.267, scale_capacity: 0.2209, traffic_ability: 0.1096 };
    var sens = dei.sensitivity;
    var cf = result.content_factors || [];
    return '<section class="rw-sec" id="l5"><details class="rw-details"><summary class="rw-details-sum"><span class="rw-sec-no">L5</span>多因子报告 / 技术细节 <span class="badge badge-sm">默认折叠 · 评审用</span><span class="rw-details-hint">三层权重 / DEI 构成 / 敏感性 / 口径审计</span></summary>' +
      '<div class="rw-details-body"><div class="grid grid-2" style="gap:12px">' +
      '<div class="mini-panel"><div class="mini-title"><span class="dot"></span>DEI 构成</div><div class="kv">' +
      '<div class="kv-row"><span class="k">' + g('DEI', dei.score != null ? Number(dei.score).toFixed(2) : '—', '类内条件化多因子综合分') + '</span><span class="v">' + U.num(dei.score, 2) + '</span></div>' +
      '<div class="kv-row"><span class="k">' + g('类内权重') + '</span><span class="v">' + ['share', 'efficiency', 'scale_capacity', 'traffic_ability'].map(function (k) { return U.num(w[k], 4); }).join(' / ') + '</span></div>' +
      '<div class="kv-row"><span class="k">全局先验权重</span><span class="v">' + ['share', 'efficiency', 'scale_capacity', 'traffic_ability'].map(function (k) { return U.num(gw[k], 4); }).join(' / ') + '</span></div>' +
      '<div class="kv-row"><span class="k">' + g('类效应') + '</span><span class="v">' + (dei.class_effect != null ? U.signed(dei.class_effect, 3) : '—') + '</span></div>' +
      '<div class="kv-row"><span class="k">' + g('coverage') + '</span><span class="v">' + U.num(dei.coverage, 3) + '</span></div></div></div>' +
      '<div class="mini-panel"><div class="mini-title"><span class="dot" style="background:var(--orange)"></span>' + g('敏感性') + ' / 置信度</div><div class="kv">' +
      '<div class="kv-row"><span class="k">±20% 区间</span><span class="v">' + (sens && sens.min != null ? '[' + U.num(sens.min, 2) + ', ' + U.num(sens.max, 2) + ']' : '—') + '</span></div>' +
      '<div class="kv-row"><span class="k">最大偏移</span><span class="v">' + U.num(sens && sens.max_delta, 2) + '</span></div>' +
      '<div class="kv-row"><span class="k">' + g('置信度') + '</span><span class="v">' + (result.confidence && result.confidence.label ? result.confidence.label : '—') + '</span></div>' +
      '<div class="kv-row"><span class="k">' + g('口径审计') + '</span><span class="v">' + U.esc((result.metric_scope && result.metric_scope.target) || 'DEI 4 维加权') + '</span></div></div></div></div>' +
      (cf.length ? '<div class="mini-panel" style="margin-top:12px"><div class="mini-title"><span class="dot" style="background:var(--green)"></span>' + g('内容因子') + ' F1–F5</div>' + cf.map(function (f) {
        return '<div class="bar-row"><span class="bar-lab"><b>' + U.esc(f.id) + '</b><span>' + U.esc(f.name || '') + '</span></span><span class="bar-track"><span class="bar-fill" style="width:' + U.clamp(f.score || 0, 0, 100) + '%;--bc:var(--green)"></span></span><span class="bar-val">' + U.num(f.score, 1) + '</span></div>';
      }).join('') + '</div>' : '') +
      (result.metric_scope ? '<div class="mini-panel" style="margin-top:12px"><div class="mini-title"><span class="dot" style="background:var(--red)"></span>口径与边界</div><div class="kv">' +
        '<div class="kv-row"><span class="k">测量对象</span><span class="v" style="max-width:70%;white-space:normal;text-align:right">' + U.esc(result.metric_scope.target || '') + '</span></div>' +
        (result.metric_scope.population ? '<div class="kv-row"><span class="k">适用人群</span><span class="v" style="max-width:70%;white-space:normal;text-align:right">' + U.esc(result.metric_scope.population) + '</span></div>' : '') +
        (result.metric_scope.not_targets || []).map(function (n) { return '<div class="kv-row"><span class="k">不是</span><span class="v" style="max-width:70%;white-space:normal;text-align:right">' + U.esc(n) + '</span></div>'; }).join('') + '</div></div>' : '') +
      (result.report_md ? '<details class="rw-details" style="margin-top:12px"><summary class="rw-details-sum">诊断报告原文（markdown）<span class="rw-details-hint">可导出</span></summary><div class="rw-details-body"><div class="report-preview">' + U.md(result.report_md) + '</div></div></details>' : '') +
      '<div class="chart-note" style="margin-top:10px">DEI 是 4 维多因子测量（份额/效率/规模承接/流量能力），不是成交额/ROI 预测；E 批金标 pairwise 85.4% 含构成性效度，不能解读为预测准确率。</div></div></details></section>';
  }

  /* ---------------- L6 ---------------- */
  function l6(result) {
    return '<section class="rw-sec" id="l6"><div class="rw-sec-head"><div class="rw-sec-title"><span class="rw-sec-no">L6</span>向 AI 继续追问 <span class="badge badge-sm">自动携带当前分析上下文</span></div>' +
      '<span class="badge ' + (LF.api.state.online ? 'badge-blue' : 'badge-orange') + '">' + (LF.api.state.online ? (LF.api.state.deepseekEnabled ? 'DeepSeek 在线' : '离线助手') : '离线模式') + '</span></div>' +
      '<div class="l6-grid"><div class="chat-panel" style="height:400px"><div class="chat-body" id="l6Body" aria-live="polite"></div><div class="chat-input-wrap">' +
      '<div class="quick-chips">' + ['为什么 D-A 会低？', '具体怎么改前 3 秒？', '这条能直接投吗？', '给我一个改写草稿'].map(function (q) { return '<button class="chip chip-sm" type="button" data-l6q="' + U.esc(q) + '">' + U.esc(q) + '</button>'; }).join('') + '</div>' +
      '<div class="chat-input-row"><textarea class="chat-input" id="l6Input" rows="1" placeholder="继续追问，例如：为什么效率分低？"></textarea><button class="chat-send" type="button" id="l6Send" aria-label="发送">' + LF.icon('send', 17) + '</button></div></div></div>' +
      '<aside class="l6-side"><div class="mini-title"><span class="dot"></span>当前上下文</div><div class="kv">' +
      '<div class="kv-row"><span class="k">视频</span><span class="v">#' + U.esc(result.fid) + '</span></div>' +
      '<div class="kv-row"><span class="k">DEI</span><span class="v">' + U.num(result.dei && result.dei.score, 2) + ' / ' + U.esc((result.dei && result.dei.tier) || '—') + '</span></div>' +
      '<div class="kv-row"><span class="k">内容形态</span><span class="v">' + U.esc(result.class.archetype.primary + ' ' + result.class.archetype.label) + '</span></div>' +
      '<div class="kv-row"><span class="k">导流意图</span><span class="v">' + U.esc(result.class.intent.label) + '</span></div></div>' +
      '<div class="chart-note">追问结果仅供参考；正式结论以 L1-L5 确定性结果为准。</div></aside></div></section>';
  }

  /* ---------------- assemble + bind ---------------- */
  function resultHTML(r) {
    return '<div class="rw-shell"><div class="rw-head"><div><div class="rw-head-top"><span class="badge ' + (r.source === 'api' ? 'badge-green' : r.source === 'offline-approx' ? 'badge-orange' : 'badge-cyan') + '">' +
      ({ sample: '内置冻结样例', api: 'API 实时分析', 'offline-approx': '离线近似演示' }[r.source] || '分析结果') + '</span><span class="badge">#' + U.esc(r.fid) + '</span></div>' +
      '<div class="rw-head-title">' + U.esc(r.class.archetype.primary + ' ' + r.class.archetype.label) + ' <span class="faint">×</span> ' + U.esc(r.class.intent.label) + '</div>' +
      '<div class="rw-head-sub">' + U.esc(IA.tierPlain((r.dei && r.dei.tier) || 'B').name) + ' · DEI ' + U.num(r.dei && r.dei.score, 2) + ' · 覆盖 ' + U.num(r.dei && r.dei.coverage, 2) + '</div></div>' +
      '<div class="rw-head-actions"><div class="menu-wrap"><button class="btn btn-sm" type="button" data-act="more">' + LF.icon('file', 14) + '更多</button>' +
      '<div class="menu" id="moreMenu"><button type="button" data-act="md">' + LF.icon('download', 13) + '下载 Markdown 报告</button><button type="button" data-act="html">' + LF.icon('file', 13) + '导出 HTML 报告</button><button type="button" data-act="print">' + LF.icon('book', 13) + '打印 / 另存 PDF</button><button type="button" data-act="copy">' + LF.icon('copy', 13) + '复制结果摘要</button></div></div>' +
      '<button class="btn btn-sm btn-ghost" type="button" data-act="clear">' + LF.icon('close', 13) + '清空</button></div></div>' +
      sectionNav('l1') + sourceBanner(r) + l1(r) + l2(r) + l3(r) + l4(r) + l5(r) + l6(r) + '</div>';
  }
  function renderStageDetail(sg, result) {
    var box = document.getElementById('stageDetail'); if (!box) return;
    var t = (result.timeline || []).filter(function (x) { return x && x.stage === sg; })[0];
    var adv = ws.advice.filter(function (a) { return a.stage === sg; });
    if (!t) { box.innerHTML = '<div class="empty compact"><p>该阶段未在拆解中识别（可能缺少时间轴文案）。</p></div>'; return; }
    box.innerHTML = '<div class="stage-detail-head"><span class="tier" style="background:' + STAGE_COL[sg] + '22;color:' + STAGE_COL[sg] + '">' + sg + '</span><b>' + STAGE_NAME[sg] + '</b><span class="mono faint">' + U.num(t.start, 1) + '–' + U.num(t.end, 1) + 's</span></div>' +
      '<div class="stage-quote">' + U.esc(t.text || '（无逐段文案）') + '</div>' +
      '<div class="stage-eval"><div><b>评价</b><span>' + U.esc(stageEval(sg, result)) + '</span></div><div><b>建议</b><span>' + U.esc(adv.length ? adv[0].fix : '参考 L4 通用建议。') + '</span></div></div>' +
      (adv.length ? '<div class="stage-advice">' + adv.slice(0, 2).map(function (a) { return '<span class="chip chip-sm"><i class="chip-dot" style="--cc:' + (a.priority === 'P0' ? 'var(--orange)' : a.priority === 'P1' ? 'var(--yellow)' : 'var(--blue)') + '"></i>' + U.esc(a.priority + ' ' + a.category) + '</span>'; }).join('') + '</div>' : '');
  }
  function stageEval(sg, result) {
    var dm = { S1: 'D-D', S2: 'D-B', S3: 'D-A', S4: 'D-A' }[sg];
    var d = (result.dimensions || []).filter(function (x) { return x.id === dm; })[0];
    return d ? IA.dimValueWord(d.id, d.score) + '（关联 ' + d.id + '：' + U.num(d.score, 1) + ' 分）' : '暂无对应维度数据。';
  }
  function initPlayer(root, result) {
    var frames = framesOf(result), dur = durOf(result), tl = result.timeline || [];
    var img = root.querySelector('#playerImg'), seek = root.querySelector('#playerSeek'), cur1 = root.querySelector('#curTime'), cur2 = root.querySelector('#curTime2');
    var stageLabel = root.querySelector('#playerStage'), btns = [root.querySelector('#playerToggle'), root.querySelector('#playerToggle2')];
    var current = 0;
    function frameAt(t) { var cur = frames[0]; frames.forEach(function (f) { if (t >= f.t - 0.001) cur = f; }); return cur; }
    function renderTime(t) {
      current = Math.max(0, Math.min(dur, t));
      var f = frameAt(current);
      if (img && img.getAttribute('src') !== f.img) img.src = f.img;
      if (cur1) cur1.textContent = current.toFixed(1);
      if (cur2) cur2.textContent = current.toFixed(1) + 's';
      if (seek) seek.value = current;
      var sg = stageAt(tl, current);
      if (stageLabel) stageLabel.textContent = STAGE_NAME[sg] || '';
      root.querySelectorAll('.shot-thumb').forEach(function (b) { b.classList.toggle('active', b.getAttribute('data-idx') === String(frames.indexOf(f))); });
      root.querySelectorAll('.stage-tab').forEach(function (b) { b.classList.toggle('active', b.getAttribute('data-stage') === sg); });
      renderStageDetail(sg, result);
    }
    function setPlaying(on) {
      ws.playing = on;
      btns.forEach(function (b) { if (b) b.innerHTML = on ? LF.icon('pause', 24) : LF.icon('play', 24); });
      if (ws.timer) { clearInterval(ws.timer); ws.timer = null; }
      if (on) ws.timer = setInterval(function () { renderTime(current + 0.25 >= dur ? 0 : current + 0.25); }, 250);
    }
    ws._setPlaying = setPlaying;
    btns.forEach(function (b) { if (b) b.addEventListener('click', function () { setPlaying(!ws.playing); }); });
    if (seek) seek.addEventListener('input', function () { setPlaying(false); renderTime(Number(seek.value)); });
    root.querySelectorAll('[data-seek]').forEach(function (b) { b.addEventListener('click', function () { setPlaying(false); renderTime(Number(b.getAttribute('data-seek'))); }); });
    renderTime(0);
  }
  function buildContext(r) {
    return {
      fid: r.fid, dei: r.dei && r.dei.score, tier: r.dei && r.dei.tier,
      archetype: r.class.archetype, intent: r.class.intent,
      dimensions: (r.dimensions || []).map(function (d) { return { dim: d.id, name: d.name, score: d.score, weight: d.weight }; }),
      stage_timeline: (r.timeline || []).map(function (t) { return { stage: t.stage, start: t.start, end: t.end, text: (t.text || '').slice(0, 80) }; }),
      advice: ws.advice.slice(0, 6).map(function (a) { return { priority: a.priority, category: a.category, issue: a.issue, fix: a.fix }; })
    };
  }
  function exportMD(r) {
    var md = r.report_md || ('# 导流短视频诊断报告\n\n- fid：' + r.fid + '\n- DEI：' + U.num(r.dei && r.dei.score, 2) + '（' + ((r.dei && r.dei.tier) || '—') + ' 档）\n\n## 一句话结论\n\n' + IA.plainConclusion(r) + '\n\n## 4 维得分\n\n' + (r.dimensions || []).map(function (d) { return '- ' + d.id + ' ' + (d.name || '') + '：' + U.num(d.score, 1) + '（权重 ' + U.num(d.weight, 3) + '）'; }).join('\n') + '\n\n## 优化建议\n\n' + ws.advice.map(function (a, i) { return '### ' + (i + 1) + '. [' + a.priority + '] ' + a.stageName + ' · ' + a.category + '\n- 问题：' + a.issue + '\n- 改法：' + a.fix + (a.after ? '\n- 改后：' + a.after : ''); }).join('\n\n') + '\n\n> DEI 为多因子测量，不是成交/ROI 预测。\n');
    var ok = U.download('LIVEFLOW_report_' + r.fid + '_' + U.dateLabel() + '.md', md, 'text/markdown;charset=utf-8');
    LF.toast(ok ? { type: 'ok', title: '报告已导出', msg: 'Markdown 已开始下载' } : { type: 'err', msg: '下载失败' });
  }
  function exportHTML(r) {
    var md = r.report_md || IA.plainConclusion(r);
    var html = '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>LIVEFLOW 诊断报告</title><style>body{background:#0B1220;color:#EAF1FB;font-family:"Microsoft YaHei",system-ui,sans-serif;max-width:880px;margin:0 auto;padding:40px 24px;line-height:1.75}h1,h2,h3{color:#EAF1FB}h2{color:#35E0D0}table{border-collapse:collapse;width:100%}th,td{border:1px solid #22314F;padding:5px 8px}th{background:#16233A;color:#8CA0C0}p,li{color:#C7D5EC}blockquote{border-left:3px solid #35E0D0;padding-left:10px;color:#B7F5EF}</style></head><body>' + U.md(md) + '</body></html>';
    var ok = U.download('LIVEFLOW_report_' + r.fid + '_' + U.dateLabel() + '.html', html, 'text/html;charset=utf-8');
    LF.toast(ok ? { type: 'ok', msg: 'HTML 报告已导出' } : { type: 'err', msg: '下载失败' });
  }
  function openDraft(r, selected) {
    var template = IA.draftText(selected, r);
    var canAI = LF.api.state.online && LF.api.state.deepseekEnabled;
    LF.modal.open({
      title: '改写草稿 · ' + selected.length + ' 条建议', sub: 'L4 改造清单汇总 · AI 文本标注供参考', icon: 'edit', width: 760,
      body: '<div class="note">' + (canAI ? '可调用 DeepSeek 生成更自然的版本，也可直接使用离线模板。' : '未配置 DeepSeek：使用确定性模板生成，可直接复制给编导。') + '</div>' +
        '<div class="flex gap8" style="margin:10px 0"><button class="btn btn-sm" type="button" data-draft="template">离线模板</button>' +
        (canAI ? '<button class="btn btn-sm btn-primary" type="button" data-draft="ai">' + LF.icon('spark', 13) + 'DeepSeek 生成</button>' : '') +
        '<button class="btn btn-sm btn-ghost" type="button" data-draft="copy" style="margin-left:auto">复制</button></div>' +
        '<div class="mono-block" id="draftText" style="max-height:460px;white-space:pre-wrap">' + U.esc(template) + '</div>',
      footer: '<button class="btn" type="button" data-close="1">关闭</button><button class="btn btn-primary" type="button" data-download>下载 .md</button>',
      onMount: function (wrap) {
        var pre = wrap.querySelector('#draftText'), current = template;
        wrap.querySelectorAll('[data-draft]').forEach(function (b) {
          b.addEventListener('click', function () {
            var mode = b.getAttribute('data-draft');
            if (mode === 'template') { current = template; pre.textContent = current; return; }
            if (mode === 'copy') { U.copy(current).then(function (ok) { LF.toast({ type: ok ? 'ok' : 'warn', msg: ok ? '已复制' : '复制失败' }); }); return; }
            if (mode === 'ai') {
              pre.textContent = '正在调用 DeepSeek…';
              LF.api.narrate({ type: 'rewrite_draft', fid: r.fid, context: buildContext(r), selected: selected.map(function (a) { return { priority: a.priority, stage: a.stageName, category: a.category, issue: a.issue, fix: a.fix, after: a.after }; }) })
                .then(function (res) { var t = (res && (res.text || res.reply || (res.data && (res.data.text || res.data.reply)))) || ''; current = t || template; pre.textContent = current; LF.toast({ type: t ? 'ok' : 'warn', msg: t ? 'AI 生成，供参考' : '已回退离线模板' }); })
                .catch(function () { current = template; pre.textContent = current; LF.toast({ type: 'warn', msg: 'DeepSeek 失败，已回退离线模板' }); });
            }
          });
        });
        wrap.querySelector('[data-download]').addEventListener('click', function () { U.download('LIVEFLOW_rewrite_draft_' + U.dateLabel() + '.md', current, 'text/markdown;charset=utf-8'); });
      }
    });
  }
  function narrate(r, btn) {
    if (!(LF.api.state.online && LF.api.state.deepseekEnabled)) {
      openNarration(IA.plainConclusion(r) + '\n\n（离线：以上为确定性模板生成的通俗解读；配置 DeepSeek API Key 后可生成更自然的叙述。）', false);
      return;
    }
    var old = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<span class="spinner"></span>生成中…';
    LF.api.narrate({ type: 'plain_diagnosis', fid: r.fid, context: buildContext(r) }).then(function (res) {
      var t = (res && (res.text || res.reply || (res.data && (res.data.text || res.data.reply)))) || IA.plainConclusion(r);
      openNarration(t, true);
    }).catch(function () { openNarration(IA.plainConclusion(r) + '\n\n（DeepSeek 调用失败，已回退模板。）', false); })
      .then(function () { btn.disabled = false; btn.innerHTML = old; });
  }
  function openNarration(text, ai) {
    LF.modal.open({
      title: '通俗诊断解读', sub: ai ? 'AI 生成，供参考' : '离线确定性模板', icon: 'spark', width: 700,
      body: '<div class="note">' + (ai ? '以下文本由 DeepSeek 根据当前分析上下文生成，请结合实际情况判断。' : '以下为离线模板生成的通俗解读。') + '</div><div class="report-preview" style="max-height:420px">' + U.md(text) + '</div>',
      footer: '<button class="btn" type="button" data-close="1">关闭</button>'
    });
  }
  function offlineContextReply(r, q) {
    q = String(q || '');
    var dims = r.dimensions || [], adv = ws.advice;
    var lowest = dims.slice().sort(function (a, b) { return (a.score == null ? 99 : a.score) - (b.score == null ? 99 : b.score); })[0];
    var dei = r.dei || {};
    if (/为什么|原因|为啥/.test(q)) return '综合分 ' + U.num(dei.score, 2) + '（' + (dei.tier || '—') + ' 档）。拆开看：' + dims.map(function (d) { return (IA.dimPlain(d.id).name || d.name) + ' ' + U.num(d.score, 1); }).join(' / ') + '。\n\n最低的是 **' + (lowest ? IA.dimPlain(lowest.id).name : '—') + '**（权重 ' + U.num(lowest && lowest.weight, 3) + '），是主要拖累项。建议先做 P0：' + (adv[0] ? adv[0].issue : '') + ' → ' + (adv[0] ? adv[0].fix : '') + '。';
    if (/怎么改|改哪里|优化|建议|前 3 秒|前3秒/.test(q)) return '按优先级给你 3 条（完整建议在 L4，可勾选生成改写草稿）：\n\n' + adv.slice(0, 3).map(function (a, i) { return (i + 1) + '. **' + a.priority + ' · ' + a.category + '**：' + a.issue + '\n   - 改法：' + a.fix + (a.after ? '\n   - 改后：' + a.after : ''); }).join('\n');
    if (/能投|怎么样|好不好|值得/.test(q)) { var tp = IA.tierPlain(dei.tier || 'B'); return '分档是 **' + (dei.tier || '—') + '「' + tp.name + '」**：' + tp.desc + '。预算有限时先把 L4 的 P0 做完（通常 1–2 处），再小流量测试。'; }
    if (/草稿|改写|脚本/.test(q)) return '点 L4 底部「生成改写草稿」，勾选建议后会汇总成可给编导的清单；未选时默认用 P0+P1 前 4 条。';
    if (/案例|参考/.test(q)) return '参考同类型样例 #' + (adv[0] ? adv[0].refCase : '43') + '：在「视频分析」加载该样例，可在 L3 看阶段时间轴与关键帧，在 L4 看完整建议。';
    return '可以问：为什么某项偏低 / 具体怎么改 / 这条能不能投 / 给我改写草稿。当前 DEI ' + U.num(dei.score, 2) + '（' + (dei.tier || '—') + '），最低维度是 ' + (lowest ? IA.dimPlain(lowest.id).name : '—') + '。';
  }
  function bindL6(root, result) {
    var body = root.querySelector('#l6Body'); if (!body) return;
    var input = root.querySelector('#l6Input'), send = root.querySelector('#l6Send');
    ws.chat = [];
    function render() {
      body.innerHTML = ws.chat.map(function (m) { return '<div class="msg ' + (m.role === 'user' ? 'msg-user' : 'msg-ai') + '"><div class="msg-avatar">' + (m.role === 'user' ? '你' : LF.icon('spark', 14)) + '</div><div class="msg-bubble">' + U.md(m.content) + '</div></div>'; }).join('') +
        (ws.chatPending ? '<div class="msg msg-ai"><div class="msg-avatar">' + LF.icon('spark', 14) + '</div><div class="msg-bubble"><span class="typing"><i></i><i></i><i></i></span></div></div>' : '');
      body.scrollTop = body.scrollHeight;
    }
    ws.chat.push({ role: 'assistant', content: '我已带上当前视频的分析上下文。可以问我 **为什么某项偏低 / 具体怎么改 / 能不能投 / 要改写草稿**。' });
    render();
    function ask(q) {
      q = String(q || '').trim(); if (!q || ws.chatPending) return;
      ws.chat.push({ role: 'user', content: q }); ws.chatPending = true; render(); if (input) input.value = '';
      var ctx = '【当前分析上下文】fid=' + result.fid + '，DEI=' + U.num(result.dei && result.dei.score, 2) + '（' + ((result.dei && result.dei.tier) || '') + '），内容形态=' + result.class.archetype.primary + '，意图=' + result.class.intent.label + '，维度=' + (result.dimensions || []).map(function (d) { return d.id + ':' + U.num(d.score, 1); }).join('/') + '。';
      var messages = [{ role: 'system', content: '你是导流短视频诊断助手。基于给定上下文用通俗中文回答，不编造数据。' }, { role: 'user', content: ctx + '\n\n追问：' + q }];
      function done(txt) { ws.chatPending = false; ws.chat.push({ role: 'assistant', content: '> 离线模式回答\n\n' + txt }); render(); }
      if (LF.api.state.online) LF.api.chat(messages).then(function (res) { var d = (res && res.data) ? res.data : res; ws.chatPending = false; ws.chat.push({ role: 'assistant', content: d.reply || d.message || '（空回复）' }); render(); })
        .catch(function () { done(offlineContextReply(result, q)); });
      else setTimeout(function () { done(offlineContextReply(result, q)); }, 380);
    }
    if (send) send.addEventListener('click', function () { ask(input.value); });
    if (input) input.addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(input.value); } });
    root.querySelectorAll('[data-l6q]').forEach(function (b) { b.addEventListener('click', function () { ask(b.getAttribute('data-l6q')); }); });
  }
  function bindWorkspace(root, result) {
    root.querySelectorAll('[data-section]').forEach(function (b) { b.addEventListener('click', function () { IA.scrollToSection(b.getAttribute('data-section')); }); });
    try {
      if ('IntersectionObserver' in window && !root.__spy) {
        root.__spy = new IntersectionObserver(function (ents) { ents.forEach(function (en) { if (en.isIntersecting) root.querySelectorAll('[data-section]').forEach(function (x) { x.classList.toggle('active', x.getAttribute('data-section') === en.target.id); }); }); }, { rootMargin: '-25% 0px -55% 0px' });
        root.querySelectorAll('.rw-sec').forEach(function (e) { root.__spy.observe(e); });
      }
    } catch (e) { /* noop */ }
    var moreBtn = root.querySelector('[data-act="more"]'), menu = root.querySelector('#moreMenu');
    if (moreBtn && menu) {
      moreBtn.addEventListener('click', function (e) { e.stopPropagation(); menu.classList.toggle('open'); });
      document.addEventListener('click', function () { menu.classList.remove('open'); }, { once: true });
      menu.querySelectorAll('[data-act]').forEach(function (b) { b.addEventListener('click', function () {
        var a = b.getAttribute('data-act'); menu.classList.remove('open');
        if (a === 'md') exportMD(result); if (a === 'html') exportHTML(result); if (a === 'print') window.print();
        if (a === 'copy') U.copy(IA.plainConclusion(result) + '\nDEI ' + U.num(result.dei && result.dei.score, 2) + ' / ' + ((result.dei && result.dei.tier) || '')).then(function (ok) { LF.toast({ type: ok ? 'ok' : 'warn', msg: ok ? '已复制结果摘要' : '复制失败' }); });
      }); });
    }
    root.querySelectorAll('[data-act="narrate"]').forEach(function (b) { b.addEventListener('click', function () { narrate(result, b); }); });
    root.querySelectorAll('[data-act="clear"]').forEach(function (b) { b.addEventListener('click', function () { renderResult(null); }); });
    root.querySelectorAll('#diagSeg button').forEach(function (b) { b.addEventListener('click', function () {
      root.querySelectorAll('#diagSeg button').forEach(function (x) { x.classList.toggle('active', x === b); });
      root.querySelectorAll('.diag-view').forEach(function (v) { v.style.display = v.getAttribute('data-view') === b.getAttribute('data-diag') ? '' : 'none'; });
    }); });
    var gauge = root.querySelector('#chGauge');
    if (gauge) LF.charts.gauge(gauge, { value: result.dei && result.dei.score != null ? Number(result.dei.score) : 0, tier: (result.dei && result.dei.tier) || 'B', thresholds: thresholds(), height: 230, label: 'DEI · 类内条件化', minimal: true });
    var radar = root.querySelector('#chRadar');
    if (radar) {
      var dims = result.dimensions || [];
      var gw = (result.dei && result.dei.weights_global_prior) || { share: 0.4025, efficiency: 0.267, scale_capacity: 0.2209, traffic_ability: 0.1096 };
      LF.charts.radar(radar, { labels: ['D-A 份额', 'D-B 效率', 'D-C 规模承接', 'D-D 流量'], values: dims.map(function (d) { return d.score || 0; }), compare: DIM_KEYS.map(function (k) { return Math.round((gw[k] || 0) * 250); }), height: 250 });
    }
    initPlayer(root, result);
    // advice
    function updateSel() {
      var n = Object.keys(ws.selected).filter(function (k) { return ws.selected[k]; }).length;
      var el = root.querySelector('#selCount'); if (el) el.textContent = String(n);
      root.querySelectorAll('[data-check]').forEach(function (cb) { var aid = cb.getAttribute('data-check'); cb.checked = !!ws.selected[aid]; var card = cb.closest('.advice2'); if (card) card.classList.toggle('selected', !!ws.selected[aid]); });
    }
    function filterCards() {
      root.querySelectorAll('#adviceList .advice2').forEach(function (card) {
        card.style.display = (ws.advFilter === 'all' || card.getAttribute('data-priority') === ws.advFilter) && (ws.stageFilter === 'all' || card.getAttribute('data-stage') === ws.stageFilter) ? '' : 'none';
      });
    }
    root.querySelectorAll('[data-check]').forEach(function (cb) { cb.addEventListener('change', function () { ws.selected[cb.getAttribute('data-check')] = cb.checked; updateSel(); }); });
    root.querySelectorAll('[data-expand]').forEach(function (b) { b.addEventListener('click', function () { var c = b.closest('.advice2'); c.classList.toggle('open'); b.innerHTML = LF.icon(c.classList.contains('open') ? 'close' : 'arrowRight', 14); }); });
    root.querySelectorAll('[data-refcase]').forEach(function (b) { b.addEventListener('click', function () { location.hash = '#/cases?fid=' + b.getAttribute('data-refcase'); }); });
    root.querySelectorAll('#advSeg button').forEach(function (b) { b.addEventListener('click', function () { root.querySelectorAll('#advSeg button').forEach(function (x) { x.classList.toggle('active', x === b); }); ws.advFilter = b.getAttribute('data-adv'); filterCards(); }); });
    root.querySelectorAll('#stageSeg button').forEach(function (b) { b.addEventListener('click', function () { root.querySelectorAll('#stageSeg button').forEach(function (x) { x.classList.toggle('active', x === b); }); ws.stageFilter = b.getAttribute('data-stage'); filterCards(); }); });
    root.querySelectorAll('[data-act="selectP0"]').forEach(function (b) { b.addEventListener('click', function () { ws.advice.filter(function (a) { return a.priority === 'P0'; }).forEach(function (a) { ws.selected[a.id] = true; }); updateSel(); }); });
    root.querySelectorAll('[data-act="clearSel"]').forEach(function (b) { b.addEventListener('click', function () { ws.selected = {}; updateSel(); }); });
    root.querySelectorAll('[data-act="draft"]').forEach(function (b) { b.addEventListener('click', function () {
      var sel = ws.advice.filter(function (a) { return ws.selected[a.id]; });
      if (!sel.length) sel = ws.advice.filter(function (a) { return a.priority === 'P0'; }).concat(ws.advice.filter(function (a) { return a.priority === 'P1'; })).slice(0, 4);
      openDraft(result, sel);
    }); });
    updateSel();
    bindL6(root, result);
    try { IA.initMotion(root); IA.stagger('.advice2, .reason-card, .factor-mini'); } catch (e) { /* noop */ }
    IA.lazyCharts();
  }

  /* ---------------- states ---------------- */
  function emptyState() {
    return '<div class="empty" style="min-height:480px"><img src="assets/brand/empty-analysis.svg" alt="" style="width:230px;max-width:60%;margin-bottom:14px"><h3>还没有分析结果</h3>' +
      '<p>左侧选择输入方式：上传 mp4 自动拆解、粘贴时间轴文案 + 画面特征，或加载内置样例（43 / 47 / 53 / 31 / 15）。提交后生成 <b>L1 总览 → L2 诊断 → L3 时间轴 → L4 建议 → L5 技术细节 → L6 追问</b> 的可交互工作区。</p>' +
      '<div class="em-actions"><button class="btn btn-primary" type="button" data-demo="43">' + LF.icon('spark', 15) + '加载内置样例 43</button><button class="btn" type="button" data-demo="31">' + LF.icon('play', 15) + '样例 31（S 档）</button><a class="btn btn-ghost" href="#/workspace">' + LF.icon('cases', 15) + '项目工作区</a></div></div>';
  }
  function loadingPanel(label) {
    var p = document.getElementById('resultPanel'); if (!p) return;
    p.innerHTML = '<div class="loading-inline" style="padding:20px 4px"><span class="spinner"></span>' + U.esc(label || '正在分析…') + '<span class="faint">若后端未启动，将自动降级到内置冻结样例</span></div>' +
      '<div class="sk-page"><div class="sk-row"><div class="sk-card"><div class="skeleton" style="height:90px"></div></div><div class="sk-card"><div class="skeleton" style="height:90px"></div></div><div class="sk-card"><div class="skeleton" style="height:90px"></div></div></div><div class="sk-card"><div class="skeleton" style="height:180px"></div></div></div>';
  }
  function fallbackCase(fid) { return ((LF.data && LF.data.cases) || {})[String(fid)] || null; }
  function renderResult(result) {
    var p = document.getElementById('resultPanel'); if (!p) return;
    if (ws.timer) { clearInterval(ws.timer); ws.timer = null; }
    ws.result = result; ws.selected = {}; ws.advFilter = 'all'; ws.stageFilter = 'all'; ws.chat = [];
    if (!result) { p.innerHTML = emptyState(); p.querySelectorAll('[data-demo]').forEach(function (b) { b.addEventListener('click', function () { loadSample(b.getAttribute('data-demo')); }); }); return; }
    p.innerHTML = resultHTML(result);
    try { bindWorkspace(p, result); } catch (e) { p.innerHTML = '<div class="errbox"><span class="err-ico">' + LF.icon('alert', 20) + '</span><div><h3>结果工作区渲染失败</h3><p class="mono">' + U.esc(e.message) + '</p><button class="btn" type="button" onclick="location.reload()">刷新重试</button></div></div>'; }
  }
  function loadSample(fid) {
    loadingPanel('正在加载内置样例 ' + fid + ' 的冻结结果…');
    var fb = fallbackCase(fid);
    function done(res) { if (!res) { LF.toast({ type: 'err', msg: '未找到样例 ' + fid }); return; } renderResult(res); activateTab('sample'); updateSampleSelection(fid); var p = document.getElementById('resultPanel'); if (p) p.scrollIntoView({ block: 'start', behavior: 'smooth' }); }
    var customerMode = false;
    try { if (window.LF && LF.mode && typeof LF.mode.isProvider === 'function') customerMode = !LF.mode.isProvider(); } catch (e) { customerMode = false; }
    if (LF.api.state.online && !customerMode) LF.api.sample(fid).then(function (raw) { done(normalizeAnalyze(raw, fb) || (fb ? caseToResult(fb, 'sample') : null)); }).catch(function () { done(fb ? caseToResult(fb, 'sample') : null); });
    else setTimeout(function () { done(fb ? caseToResult(fb, 'sample') : null); }, 240);
  }
  function runAnalyze(form) {
    loadingPanel('正在调用分析…');
    var fb = fallbackCase(form.sampleFid) || fallbackCase('43');
    if (LF.api.state.online && form.mode !== 'sample') {
      LF.api.analyze({ transcript: form.transcript, visual: form.visual, indicators: form.indicators, duration_s: form.duration, sample_id: form.sampleFid, video_id: 'ui-' + Date.now() })
        .then(function (raw) { renderResult(normalizeAnalyze(raw, fb) || offlineAnalyze(form)); LF.toast({ type: 'ok', title: '分析完成', msg: '数据来源：本机 API（/api/analyze）' }); })
        .catch(function (err) { renderResult(offlineAnalyze(form)); LF.toast({ type: 'warn', title: 'API 分析失败，已降级', msg: '使用离线近似演示；' + (err && err.message || '') }); });
    } else setTimeout(function () {
      renderResult(form.mode === 'sample' && form.sampleFid && fallbackCase(form.sampleFid) ? caseToResult(fallbackCase(form.sampleFid), 'sample') : offlineAnalyze(form));
      LF.toast({ type: 'info', title: '离线演示结果', msg: '未连接本机 API，使用规则近似；启动服务后为真实 pipeline 结果' });
    }, 400);
  }

  /* ---------------- input panel ---------------- */
  function inputPanelHTML() {
    var samples = (LF.data && LF.data.samples) || [];
    var featured = ['43', '47', '53', '31', '15'].map(function (fid) {
      var fb = fallbackCase(fid);
      var s = samples.filter(function (x) { return String(x.fid) === fid; })[0] || {};
      return { fid: fid, fb: fb, s: s };
    });
    return '<section class="panel input-panel" id="inputPanel"><div class="panel-head"><div><div class="panel-title"><span class="ico">' + LF.icon('edit', 15) + '</span>输入</div>' +
      '<div class="panel-sub">上传 / 粘贴 / 内置样例 · 也可从<a href="#/workspace" style="color:var(--cyan)">项目工作区</a>导入文件夹</div></div><span class="badge badge-sm">' + (LF.api.state.online ? 'API 就绪' : '离线可用') + '</span></div>' +
      '<div class="tabs" role="tablist"><button class="tab active" type="button" data-tab="upload" role="tab">' + LF.icon('upload', 14) + '上传 mp4</button><button class="tab" type="button" data-tab="paste" role="tab">' + LF.icon('edit', 14) + '粘贴文案</button><button class="tab" type="button" data-tab="sample" role="tab">' + LF.icon('layers', 14) + '内置样例</button></div>' +
      '<div class="tab-pane active" data-pane="upload"><div class="dropzone" id="dropzone" tabindex="0" role="button" aria-label="选择或拖入 mp4"><div class="dz-ico">' + LF.icon('upload', 22) + '</div><b>拖入 mp4，或点击选择文件</b><span>后端用 ffmpeg 抽帧 + 场景检测 + 四阶段对齐（需本机服务）</span></div>' +
      '<input type="file" id="fileInput" accept="video/mp4,video/*" hidden><div id="fileChipWrap"></div>' +
      '<div class="form-section"><h4>拆解选项</h4><div class="field"><label class="lbl">逐段文案（可选）</label><textarea class="textarea" id="decompTranscript" rows="3" placeholder="0.0-6.0 89不是一瓶…"></textarea></div>' +
      '<div class="field-row" style="margin-top:9px"><button class="btn btn-primary" type="button" id="btnDecompose">' + LF.icon('play', 14) + '开始拆解</button><button class="btn" type="button" id="btnDemoDecomp">' + LF.icon('spark', 14) + '样例 43 拆解</button></div>' +
      '<div class="chart-note" style="margin-top:9px">离线模式下无法拆解新视频（需后端 ffmpeg）；可先查看内置样例 43 的真实拆解。</div></div></div>' +
      '<div class="tab-pane" data-pane="paste"><div class="field"><label class="lbl">时间轴文案 <span class="hint">可只写文字，无时间轴按字数均分</span></label><textarea class="textarea" id="paTranscript" rows="6" placeholder="0.0-6.3 89不是一瓶…"></textarea></div>' +
      '<div class="field-row" style="margin-top:9px"><div class="field"><label class="lbl">时长（秒）</label><input class="input" id="paDuration" type="number" min="3" max="600" value="33.7"></div><div class="field"><label class="lbl">钩子类型</label><select class="select" id="paHookType">' + ['优惠稀缺前置', '痛点前置', '结果前置', '反常识/悬念', '人群点名'].map(function (h) { return '<option>' + h + '</option>'; }).join('') + '</select></div></div>' +
      '<div class="form-section"><h4>画面语义特征（rubric 1–3）</h4><div class="form-grid">' +
      '<div class="field"><label class="lbl">钩子强度</label><select class="select" id="paHook"><option value="1">1 · 弱</option><option value="2" selected>2 · 中</option><option value="3">3 · 强</option></select></div>' +
      '<div class="field"><label class="lbl">机制强度</label><select class="select" id="paMech"><option value="1">1 · 弱</option><option value="2" selected>2 · 中</option><option value="3">3 · 强</option></select></div>' +
      '<div class="field"><label class="lbl">CTA 强度</label><select class="select" id="paCta"><option value="1">1 · 弱</option><option value="2" selected>2 · 中</option><option value="3">3 · 强</option></select></div>' +
      '<div class="field"><label class="lbl">画面质量</label><select class="select" id="paVisual"><option value="1">1 · 低</option><option value="2" selected>2 · 中</option><option value="3">3 · 高</option></select></div></div>' +
      '<div class="flex gap12 wrap" style="margin-top:9px"><label class="switch"><input type="checkbox" id="paProof" checked><span class="track"></span>有演示/对比证明</label><label class="switch"><input type="checkbox" id="paPresenter"><span class="track"></span>真人出镜</label></div></div>' +
      '<div class="form-section"><h4>实测指标 I1–I9（可选 · 0–100，填入后切换「实测校准」口径）</h4><div class="form-grid" style="gap:8px">' + ['I1', 'I2', 'I3', 'I4', 'I5', 'I6', 'I7', 'I8', 'I9'].map(function (id) { return '<div class="field"><label class="lbl mono">' + id + '</label><input class="input input-sm" type="number" min="0" max="100" step="0.1" id="paInd' + id + '" placeholder="—"></div>'; }).join('') + '</div></div>' +
      '<div class="form-section"><button class="btn btn-primary btn-block" type="button" id="btnAnalyze">' + LF.icon('play', 15) + '开始分析</button><div class="chart-note" style="margin-top:8px">' + (LF.api.state.online ? '调用本机 /api/analyze（真实 skill pipeline）。' : '当前离线：使用前端规则近似演示（结果区明确标注，非正式评分）。') + '</div></div></div>' +
      '<div class="tab-pane" data-pane="sample"><div class="stack" style="gap:8px" id="sampleList">' + featured.map(function (f) {
        var fb = f.fb, score = fb ? fb.dei.score : f.s.dei, tier = fb ? fb.dei.tier : f.s.tier;
        var arch = fb ? fb.class.archetype.primary + ' ' + fb.class.archetype.label : (f.s.archetype_label || '');
        return '<button class="case-card" type="button" data-sample="' + f.fid + '" style="width:100%;text-align:left"><div class="case-cover"><img src="assets/cases/' + f.fid + '/cover.jpg" alt="" loading="lazy"><span class="tier tier-' + U.esc(tier) + ' case-tier">' + U.esc(tier) + '</span></div>' +
          '<span class="case-body"><span class="case-top"><span class="case-fid">#' + f.fid + '</span><span class="case-name">' + U.esc(arch) + '</span></span><span class="case-meta"><span>' + U.esc(fb ? fb.class.intent.label : f.s.intent_label) + '</span><span>真实 Y ' + (f.s.y != null ? U.num(f.s.y, 1) + '%' : '—') + '</span></span>' +
          '<span class="case-dei"><b>' + U.num(score, 2) + '</b><span>DEI · ' + U.esc(tier) + ' 档</span></span></span><span class="qa-arrow">' + LF.icon('arrowRight', 15) + '</span></button>';
      }).join('') + '</div><button class="btn btn-primary btn-block" type="button" id="btnLoadSample" style="margin-top:12px" disabled>' + LF.icon('play', 15) + '加载选中样例结果</button>' +
      '<div class="chart-note" style="margin-top:8px">内置样例为 skill examples/outputs_v2 冻结产物：含真实拆解（43）、分类、DEI 与完整建议。</div></div></section>';
  }
  function activateTab(name) {
    document.querySelectorAll('#inputPanel .tab').forEach(function (t) { var on = t.getAttribute('data-tab') === name; t.classList.toggle('active', on); t.setAttribute('aria-selected', on ? 'true' : 'false'); });
    document.querySelectorAll('#inputPanel .tab-pane').forEach(function (p) { p.classList.toggle('active', p.getAttribute('data-pane') === name); });
  }
  function updateSampleSelection(fid) {
    document.querySelectorAll('#sampleList [data-sample]').forEach(function (b) { var on = b.getAttribute('data-sample') === String(fid); b.classList.toggle('active', on); b.style.borderColor = on ? 'rgba(53,224,208,.55)' : ''; });
    var btn = document.getElementById('btnLoadSample'); if (btn) { btn.disabled = false; btn.setAttribute('data-fid', fid); }
  }
  function collectForm() {
    function val(id) { var e = document.getElementById(id); return e ? e.value : ''; }
    function chk(id) { var e = document.getElementById(id); return !!(e && e.checked); }
    var inds = {};
    ['I1', 'I2', 'I3', 'I4', 'I5', 'I6', 'I7', 'I8', 'I9'].forEach(function (k) { var v = val('paInd' + k); if (v !== '') inds[k] = Number(v); });
    return { mode: 'paste', transcript: val('paTranscript'), duration: Number(val('paDuration') || 30), hookType: val('paHookType'), hookStrength: Number(val('paHook') || 2), mechStrength: Number(val('paMech') || 2), ctaStrength: Number(val('paCta') || 2), visualScore: Number(val('paVisual') || 2), hasProof: chk('paProof'), presenter: chk('paPresenter'), longText: (val('paTranscript') || '').length > 120, indicators: inds, visual: { first3s_visual: val('paHookType'), hook_strength: Number(val('paHook') || 2), product_visibility: Number(val('paVisual') || 2), demo_presence: chk('paProof') ? 1 : 0 }, sampleFid: '43' };
  }
  function bindInputs(ctx) {
    var el = ctx.el;
    el.querySelectorAll('#inputPanel .tab').forEach(function (t) { t.addEventListener('click', function () { activateTab(t.getAttribute('data-tab')); }); });
    var dz = el.querySelector('#dropzone'), fi = el.querySelector('#fileInput'), chip = el.querySelector('#fileChipWrap'), btnD = el.querySelector('#btnDecompose'), currentFile = null;
    function setFile(f) {
      currentFile = f; if (!f) { chip.innerHTML = ''; return; }
      chip.innerHTML = '<div class="file-chip"><span class="fc-ico">' + LF.icon('file', 16) + '</span><span class="fc-name">' + U.esc(f.name) + '</span><span class="fc-size">' + (f.size / 1024 / 1024).toFixed(1) + ' MB</span><button class="icon-btn sm" type="button" data-remove>' + LF.icon('close', 14) + '</button></div>';
      chip.querySelector('[data-remove]').addEventListener('click', function (e) { e.stopPropagation(); setFile(null); });
    }
    if (dz) {
      dz.addEventListener('click', function () { fi.click(); });
      dz.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fi.click(); } });
      dz.addEventListener('dragover', function (e) { e.preventDefault(); dz.classList.add('drag'); });
      dz.addEventListener('dragleave', function () { dz.classList.remove('drag'); });
      dz.addEventListener('drop', function (e) { e.preventDefault(); dz.classList.remove('drag'); var f = e.dataTransfer.files && e.dataTransfer.files[0]; if (f) setFile(f); });
    }
    if (fi) fi.addEventListener('change', function () { if (fi.files[0]) setFile(fi.files[0]); });
    if (btnD) btnD.addEventListener('click', function () {
      if (!currentFile) { LF.toast({ type: 'warn', msg: '请先选择一个 mp4 文件' }); return; }
      if (!LF.api.state.online) { LF.toast({ type: 'warn', title: '离线模式无法拆解新视频', msg: '先启动 start.bat；当前展示内置样例 43 拆解。' }); loadDecompose('43'); return; }
      loadingPanel('正在上传并拆解视频（ffmpeg 抽帧 + 场景检测）…');
      LF.api.decompose(currentFile).then(function (raw) {
        var d = (raw && raw.data) ? raw.data : raw, decomp = d.decomposition || d;
        renderResult({ source: 'decompose', fid: d.fid || currentFile.name, dei: null, calibers: {}, class: { archetype: nArch({ primary: 'K1', label: '利益机制型' }), intent: nIntent('B') }, dimensions: [], indicators: [], content_factors: [], advice: { items: [], summary: {}, disclaimers: [] }, timeline: decomp.stage_timeline || [], decomposition: decomp, report_md: '', confidence: null, flags: {}, raw: d });
        LF.toast({ type: 'ok', title: '拆解完成', msg: '已生成镜头/阶段/关键帧' });
      }).catch(function (err) { LF.toast({ type: 'err', title: '拆解失败', msg: err && err.message || '' }); });
    });
    var demo = el.querySelector('#btnDemoDecomp'); if (demo) demo.addEventListener('click', function () { loadDecompose('43'); });
    var btnA = el.querySelector('#btnAnalyze'); if (btnA) btnA.addEventListener('click', function () { runAnalyze(collectForm()); });
    el.querySelectorAll('#sampleList [data-sample]').forEach(function (b) { b.addEventListener('click', function () { updateSampleSelection(b.getAttribute('data-sample')); }); b.addEventListener('dblclick', function () { loadSample(b.getAttribute('data-sample')); }); });
    var bls = el.querySelector('#btnLoadSample'); if (bls) bls.addEventListener('click', function () { loadSample(bls.getAttribute('data-fid') || '43'); });
  }
  function loadDecompose(fid) {
    var c = fallbackCase(fid);
    if (!c || !c.decomposition) { LF.toast({ type: 'err', msg: '内置样例 ' + fid + ' 没有拆解数据' }); return; }
    loadingPanel('正在加载内置样例 ' + fid + ' 的拆解…');
    setTimeout(function () {
      var d = Object.assign({}, c.decomposition, { shot_thumbs: (c.decomposition.shots || []).map(function (s) { return 'assets/cases/' + fid + '/shot_' + s.index + '.jpg'; }) });
      renderResult({ source: 'decompose', fid: fid, dei: null, calibers: {}, class: { archetype: nArch({ primary: 'K1', label: '利益机制型' }), intent: nIntent('B') }, dimensions: [], indicators: [], content_factors: [], advice: { items: [], summary: {}, disclaimers: [] }, timeline: d.stage_timeline || [], decomposition: d, report_md: '', confidence: null, flags: {}, raw: null });
    }, 220);
  }

  /* ---------------- workspace result hook ---------------- */
  function renderWorkspaceAnalysis(analysis) {
    var res = normalizeAnalyze(analysis, null);
    if (!res) return false;
    res.source = 'api';
    renderResult(res);
    return true;
  }
  LF.analyze = LF.analyze || {};
  LF.analyze.renderWorkspaceAnalysis = renderWorkspaceAnalysis;

  function render(ctx) {
    ctx.el.innerHTML = '<div class="page" data-page="analyze"><div class="page-head"><div><div class="kicker">ANALYZE · 视频分析</div>' +
      '<h1 class="page-title">视频分析 <span class="badge badge-cyan">拆解 → 分类 → DEI → 建议</span></h1>' +
      '<div class="page-sub">结果不是文件，而是一个可交互的多层级工作区：L1 总览 → L2 诊断 → L3 时间轴 → L4 建议 → L5 技术细节 → L6 追问。所有术语可悬停查看通俗解释。</div></div>' +
      '<div class="page-actions"><a class="btn" href="#/workspace">' + LF.icon('cases', 15) + '项目工作区</a><a class="btn" href="#/cases">' + LF.icon('layers', 15) + '案例库</a></div></div>' +
      '<div class="analyze-grid">' + inputPanelHTML() + '<section class="panel result-panel" id="resultPanel" aria-live="polite"></section></div></div>';
    bindInputs(ctx);
    renderResult(null);
    var p = ctx.params || {};
    if (p.tab) activateTab(p.tab);
    if (LF.state && LF.state.workspaceAnalysis) {
      var ok = renderWorkspaceAnalysis(LF.state.workspaceAnalysis);
      LF.state.workspaceAnalysis = null;
      if (ok) return;
    }
    if (p.decompose) { activateTab('upload'); loadDecompose(p.decompose); }
    else if (p.sample) { activateTab('sample'); updateSampleSelection(p.sample); loadSample(p.sample); }
    // URL-driven demo tweaks (screenshots / deep links)
    setTimeout(function () {
      var shell = ctx.el.querySelector('.rw-shell');
      if (shell && p.zoom) {
        var z = Number(p.zoom);
        if (z > 0.4 && z < 1.2) shell.style.zoom = String(z);
      }
      if (p.expand) {
        var cards = ctx.el.querySelectorAll('#adviceList .advice2');
        for (var i = 0; i < Math.min(3, cards.length); i++) {
          cards[i].classList.add('open');
          var btn = cards[i].querySelector('[data-expand]'); if (btn) btn.innerHTML = LF.icon('close', 14);
        }
        var l4 = document.getElementById('l4');
        if (l4) l4.scrollIntoView({ block: 'start' });
        setTimeout(function () {
          var view = document.getElementById('view');
          var sec = document.getElementById('l4');
          if (view && sec) view.scrollTop = sec.offsetTop - 64;
        }, 260);
        var p0 = ctx.el.querySelector('[data-act="selectP0"]');
        if (p0) p0.click();
      }
    }, 900);
    try { IA.initMotion(ctx.el); } catch (e) { /* noop */ }
  }

  LF.pages.analyze = { render: render };
})();
