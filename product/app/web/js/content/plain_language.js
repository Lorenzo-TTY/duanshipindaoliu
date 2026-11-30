/* =============================================================================
   LIVEFLOW Quant Studio · content/plain_language.js
   通俗语言层（v1.0.0）· 把量化结果翻译成商家/运营看得懂的话
   -----------------------------------------------------------------------------
   内容（对应产品架构 v1.1 §2/§3）：
   1) 分档通俗映射：S 标杆样板 / A 值得投放 / B 及格线 / C 需要优化 / D 建议重做
      （并保留模型标签 S-标杆/A-优秀/B-合格/C-偏弱/D-待优化；说明 v2 DEI 口径与 v1 差异）
   2) 一句话结论模板（按类别/维度短板/分档组合，≥20 条，参数化）
   3) 「为什么」解释模板（维度低 → 通俗因果；内容因子/类别/意图）
   4) 同类基准对比文案（n=35 冻结分布）
   5) 免责话术（不承诺成交、不夸大）
   6) 便捷函数：PLAIN.plainSummary(analysis) 直接产出 L1 总览；PLAIN.toPromptContext
      给 DeepSeek narrate 用；PLAIN.explainMetric 给图表 tooltip 用。
   纯 JS 零依赖；可作为 <script> 引入，也可 node require 自检。
   导出：window.PLAIN
   ========================================================================== */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  root.PLAIN = api;
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
})(typeof window !== 'undefined' ? window : globalThis, function (root) {
  'use strict';

  var VERSION = '1.0.0';
  var MODEL_VERSION = '2.0.0-frozen';
  var UPDATED_AT = '2026-11-06';
  var DIMS = ['D-A', 'D-B', 'D-C', 'D-D'];
  var DIM_NAMES = { 'D-A': '导流份额', 'D-B': '引流效率', 'D-C': '规模与承接', 'D-D': '流量能力' };
  var DIM_GLOSS = { 'D-A': 'dim_da', 'D-B': 'dim_db', 'D-C': 'dim_dc', 'D-D': 'dim_dd' };
  var DIM_SHORT = { 'D-A': '份额', 'D-B': '效率', 'D-C': '规模承接', 'D-D': '流量能力' };
  var FACTOR_NAMES = {
    F1_hook: '钩子力', F2_proof: '证明力', F3_mechanism: '机制力', F4_visual: '画面力', F5_structure: '结构力'
  };
  var ARCHETYPE_NAMES = {
    K1: '利益机制型', K2: '效果证明型', K3: '教程演示型',
    K4: '剧情/情绪型', K5: '真人种草型', K6: '无口播纯画面型'
  };
  var INTENT_NAMES = { A: '强进房', B1: '弱进房-挂车', B2: '弱进房-搜索橱窗', C: '无导流意图', B: '弱进房' };

  /* ---------------------------------------------------------------- utils */
  function num(v) {
    if (v === null || v === undefined || v === '') { return null; }
    var n = Number(v);
    return isFinite(n) ? n : null;
  }
  function firstDefined() {
    for (var i = 0; i < arguments.length; i++) {
      if (arguments[i] !== null && arguments[i] !== undefined && arguments[i] !== '') { return arguments[i]; }
    }
    return null;
  }
  function round1(v) { var n = num(v); return n == null ? null : Math.round(n * 10) / 10; }
  function fmt(v, d) {
    var n = num(v);
    if (n == null) { return '—'; }
    var digits = d == null ? 1 : d;
    return n.toFixed(digits).replace(/\.0$/, '');
  }
  function clamp(v, a, b) { return Math.min(b, Math.max(a, v)); }
  function isArr(x) { return Object.prototype.toString.call(x) === '[object Array]'; }
  function uniq(xs) {
    var seen = {}, out = [];
    (xs || []).forEach(function (x) { if (!seen[x]) { seen[x] = 1; out.push(x); } });
    return out;
  }

  /* ------------------------------------------------------------- 分档映射 */
  var TIERS = {
    S: {
      code: 'S', label: '标杆样板', modelLabel: 'S-标杆',
      range: 'DEI ≥ 67.04（参考样本前 20%）', min: 67.04, max: 100, order: 0,
      color: '#35E0D0', tone: '肯定 + 提醒可复制点',
      oneLiner: '同类前 20%：结构完整、证明和进房理由都在线，可以当模板来拆。',
      meaning: '多因子综合表现强：通常四阶段齐全、证明可验证、进房理由明确。',
      advice: [
        '把它当模板：记下 0–3 秒钩子、S2 证明组合、S4「机制→进房→时间」三件套，做成你账号的固定套路。',
        '确认高分不是靠曝光/投放堆出来的：看 D-D 流量能力与付费占比，必要时在报告里标注。',
        '下一步做 A/B：只改 1 个变量（比如换一种钩子），不要一次全改，否则看不出是哪一步起作用。'
      ],
      caution: 'S 档也可能有个别维度偏弱，别因为总分高就忽略短板。',
      notSay: ['不要对外宣称「这条能爆/保证成交」——本模型不做流量与成交预测。']
    },
    A: {
      code: 'A', label: '值得投放', modelLabel: 'A-优秀',
      range: '54.90–67.04（参考样本 60–80 分位）', min: 54.9, max: 67.04, order: 1,
      color: '#5AB8FF', tone: '认可 + 指出 1–2 个可提升点',
      oneLiner: '同类中上：结构基本成立，把 1–2 个短板补上就有机会进 S。',
      meaning: '至少两个维度较强、没有致命结构缺口；常见短板集中在 CTA 或某一维证据。',
      advice: [
        '先补最低的那个维度——通常补短板比继续堆强项更容易拉总分。',
        '检查 S3 机制 / S4 进房三件套是否完整、是不是只出现在最后 1 秒。',
        '保持现有强项（钩子或证明），改动集中在 1–2 处，方便改完对比。'
      ],
      caution: 'A 档和 B 档有时只差几分，改动后建议复测对比，别一次全改。',
      notSay: ['不要把 A 档说成「已经稳了」——分档是相对位置，不是效果承诺。']
    },
    B: {
      code: 'B', label: '及格线', modelLabel: 'B-合格',
      range: '46.02–54.90（参考样本 40–60 分位）', min: 46.02, max: 54.9, order: 2,
      color: '#FFC857', tone: '中性 + 强调「改一改就能有效」',
      oneLiner: '同类中位：能跑，但没有明显优势，属于「改一改就有效」的性价比区间。',
      meaning: '四阶段大概率都有，但每段都不够扎实；常见是证明不可验证或进房理由偏弱。',
      advice: [
        '先补导流链路（S3 机制 + S4 进房三件套），这通常是最快见效的一步。',
        '把 30 秒内没给出证据的卖点删掉，或者补上对应的画面证据。',
        '别急着加投放：内容不成立时加量只会放大浪费。'
      ],
      caution: 'B 档最容易「感觉还行」就放着；建议至少做一次 P0 修改并复测。',
      notSay: ['不要用「及格」暗示「已经没问题」——B 档仍有明确的升级空间。']
    },
    C: {
      code: 'C', label: '需要优化', modelLabel: 'C-偏弱',
      range: '38.52–46.02（参考样本 20–40 分位）', min: 38.52, max: 46.02, order: 3,
      color: '#FF9F5A', tone: '具体 + 先改一个点',
      oneLiner: '低于同类中位：通常有一个明确短板在拖后腿，先修短板，别急着加量投放。',
      meaning: '存在结构性缺口：如缺进房指令、证明为 0、或某一维度明显拖分。',
      advice: [
        '先定位最低维度，再检查导流意图（是不是 C 或 B1）。',
        '按 P0 建议只改 1–2 处，改完复测对比；不要同时大改结构与话术。',
        '修完短板再考虑钩子/画面优化，P2 先放一放。'
      ],
      caution: 'C 档里可能有数据缺失导致的「假低分」，先看 coverage 和缺失指标。',
      notSay: ['不要说「这条没救了」——C 档按 P0 修改后有明显提升空间。']
    },
    D: {
      code: 'D', label: '建议重做', modelLabel: 'D-待优化',
      range: 'DEI < 38.52（参考样本后 20%）', min: 0, max: 38.52, order: 4,
      color: '#FF5C5C', tone: '直接 + 给重做顺序',
      oneLiner: '同类后 20%：多半是结构性问题，按四阶段重搭比小修更快。',
      meaning: '导流链路断裂或产品证明缺失；小修小补收益有限。',
      advice: [
        '先确认不是数据缺失造成的「假低分」（看 coverage 和 flags）。',
        '按「S2 产品证明 → S3 机制 → S4 进房」的顺序重做，先保证链路完整。',
        '重做时保留原视频里可用的素材（真实演示、用户反馈），不要全部推翻。'
      ],
      caution: '重做不是把话术堆满：一个主卖点 + 一个证明 + 一个进房指令就够。',
      notSay: ['不要用 D 档否定商家整体能力——它只针对这一条视频的内容结构。']
    }
  };
  var TIER_ORDER = ['S', 'A', 'B', 'C', 'D'];
  var THRESHOLDS = { S: 67.04, A: 54.9, B: 46.02, C: 38.52 };
  var TIER_SYSTEM_NOTE = '分档是这条视频在「同类参考样本（n=35）」里的相对位置，不是绝对能力评级，也不是平台流量评级；'
    + 'v1 内容评分另有阈值（S≥80.3 / A≥73.2 / B≥67.4 / C≥64.7），两套分数不能直接比较。';

  var V1 = {
    version: '1.0-frozen',
    thresholds: { S: 80.3, A: 73.2, B: 67.4, C: 64.7, D: 0 },
    labels: { S: '标杆', A: '优秀', B: '合格', C: '偏弱', D: '待优化' },
    note: 'v1 是「内容导流力」两维评分卡（钩子 0.80 + 画面 0.20），v2 是多因子效果测量（4 维/9 指标/DEI）；'
      + 'v1 分高不等于 v2 DEI 高，报告里两套分数并列展示、不混用。'
  };

  var DEI_CALIBER = {
    content: {
      key: 'content', label: '内容评估',
      short: '还没有实测数据，用内容因子（钩子/证明/机制/画面/结构）估出的 DEI。',
      note: '只解释「内容导流潜力」，不代表真实效果；置信度会打折，不建议拿它做考核或跨视频排名。',
      glossId: 'dei_content'
    },
    measured: {
      key: 'measured', label: '实测校准',
      short: '有实测/截图指标（引流占比、进房效率、承接/成交等）时算出的 DEI。',
      note: '比内容评估更硬，但仍需覆盖率≥0.75 才有效；同批次可比，不能预测成交。',
      glossId: 'dei_measured'
    }
  };

  /* --------------------------------------------------------- 同类基准对比 */
  var BENCHMARK = {
    n: 35,
    mean: 51.88, median: 49.78, min: 14.87, max: 80.36,
    q25: 40.07, q75: 66.15,
    p20: 38.52, p40: 46.02, p60: 54.9, p80: 67.04,
    note: '分布来自 v2.0.0-frozen 冻结重算（n=35 有效样本，DEI_class 口径）；分位数为参考区间，不是及格线。',
    tierDist: { S: 10, A: 12, B: 11, C: 12, D: 9 }
  };

  /* -------------------------------------------------------- 分档工具函数 */
  function tierCodeOf(score) {
    var s = num(score);
    if (s == null) { return null; }
    if (s >= THRESHOLDS.S) { return 'S'; }
    if (s >= THRESHOLDS.A) { return 'A'; }
    if (s >= THRESHOLDS.B) { return 'B'; }
    if (s >= THRESHOLDS.C) { return 'C'; }
    return 'D';
  }
  function tierOf(score) {
    var code = tierCodeOf(score);
    if (!code) { return null; }
    var t = TIERS[code];
    var s = num(score);
    var out = {};
    for (var k in t) { if (Object.prototype.hasOwnProperty.call(t, k)) { out[k] = t[k]; } }
    out.score = s;
    out.rangeText = t.range;
    out.next = null;
    if (code !== 'S') {
      var next = TIERS[TIER_ORDER[TIER_ORDER.indexOf(code) - 1]];
      out.next = { code: next.code, label: next.label, gap: round1(Math.max(0, next.min - s)) };
    }
    return out;
  }
  function tierLabel(score) {
    var t = tierOf(score);
    return t ? t.code + '-' + t.label : '—';
  }
  function positionOf(score) {
    var s = num(score);
    if (s == null) { return '暂无数据'; }
    if (s >= BENCHMARK.p80) { return '参考样本前 20%'; }
    if (s >= BENCHMARK.p60) { return '参考样本 60–80 分位'; }
    if (s >= BENCHMARK.p40) { return '参考样本 40–60 分位（中位附近）'; }
    if (s >= BENCHMARK.p20) { return '参考样本 20–40 分位'; }
    return '参考样本后 20%';
  }

  /* ------------------------------------------------ analysis 归一化（只读） */
  function pushFlag(flags, code) { if (code && flags.indexOf(code) < 0) { flags.push(code); } }
  function normalize(analysis) {
    var a = analysis || {};
    var deiObj = (a.dei && typeof a.dei === 'object') ? a.dei : null;
    var score = num(typeof a.dei === 'number' ? a.dei : firstDefined(deiObj && deiObj.score, a.dei_score, a.score));
    var classObj = (a.class && typeof a.class === 'object') ? a.class : {};
    var archeObj = (classObj.archetype && typeof classObj.archetype === 'object') ? classObj.archetype : {};
    var intentObj = (classObj.intent && typeof classObj.intent === 'object') ? classObj.intent : {};
    var archetype = firstDefined(
      a.archetype, a.archetype_id, classObj.id, classObj.primary,
      archeObj.primary, archeObj.id, a.primary_archetype
    );
    var intent = firstDefined(
      a.intent, a.intent_id, classObj.intent_id, intentObj.primary, intentObj.id
    );
    if (intent && intent !== 'A' && intent !== 'B1' && intent !== 'B2' && intent !== 'C' && intent !== 'B') {
      intent = intentObj.family || null;
    }
    var dims = {};
    if (a.dims && typeof a.dims === 'object') {
      DIMS.forEach(function (d) { dims[d] = num(a.dims[d]); });
    }
    if (isArr(a.dimensions)) {
      a.dimensions.forEach(function (d) {
        if (!d) { return; }
        var key = d.id || d.key;
        if (DIMS.indexOf(key) >= 0) { dims[key] = num(firstDefined(d.score, d.value)); }
      });
    }
    var factors = {};
    if (isArr(a.content_factors)) {
      a.content_factors.forEach(function (f) {
        if (!f) { return; }
        var key = f.id || f.key;
        if (key) { factors[key] = num(firstDefined(f.score, f.value)); }
      });
    } else if (a.factors && typeof a.factors === 'object') {
      for (var fk in a.factors) { factors[fk] = num(a.factors[fk]); }
    }
    var indicators = {};
    if (isArr(a.indicators)) {
      a.indicators.forEach(function (it) {
        if (!it || !it.id) { return; }
        indicators[it.id] = {
          id: it.id, name: it.name || it.id, score: num(firstDefined(it.score, it.pct, it.value)),
          available: it.available !== false && num(firstDefined(it.score, it.pct, it.value)) != null
        };
      });
    } else if (a.indicators && typeof a.indicators === 'object') {
      for (var ik in a.indicators) {
        var iv = a.indicators[ik];
        if (iv && typeof iv === 'object') {
          indicators[ik] = { id: ik, name: iv.name || ik, score: num(firstDefined(iv.pct, iv.score, iv.value)), available: iv.available !== false };
        }
      }
    }
    var coverage = num(firstDefined(
      deiObj && deiObj.coverage, a.dei_coverage, a.coverage,
      (a.dei && typeof a.dei === 'number') ? a.coverage : null
    ));
    var confVal = num(firstDefined(
      a.confidence && typeof a.confidence === 'object' ? a.confidence.value : a.confidence,
      a.conf_score, a.conf
    ));
    var flags = [];
    if (isArr(a.flags)) {
      a.flags.forEach(function (f) { pushFlag(flags, (f && f.code) || f); });
    }
    if (a.data_flags && isArr(a.data_flags)) { a.data_flags.forEach(function (f) { pushFlag(flags, f); }); }
    var mixed = num(firstDefined(classObj.mixed, a.dual_label, a.mixed));
    var secondary = firstDefined(classObj.secondary, a.archetype_secondary, a.secondary);
    var tierCode = firstDefined(a.tier, a.dei_tier, deiObj && deiObj.tier);
    if (!tierCode && score != null) { tierCode = tierCodeOf(score); }
    var mode = firstDefined(
      deiObj && deiObj.mode, a.caliber, a.dei_caliber,
      a.source === 'measured' ? 'measured' : a.source === 'proxy' ? 'content' : null,
      a.engine === 'v1' ? 'content' : null,
      (isArr(a.indicators) && a.indicators.some(function (x) { return x && x.available === true; })) ? 'measured' : null,
      (isArr(a.content_factors) && a.content_factors.length && !isArr(a.indicators)) ? 'content' : null
    );
    if (mode !== 'content' && mode !== 'measured') {
      mode = (isArr(a.indicators) && a.indicators.length) ? 'measured' : 'content';
    }
    var dimsAvailable = DIMS.filter(function (d) { return dims[d] != null; });
    var lows = dimsAvailable.slice().sort(function (x, y) { return dims[x] - dims[y]; });
    var highs = dimsAvailable.slice().sort(function (x, y) { return dims[y] - dims[x]; });
    var missingIndicators = [];
    if (isArr(a.indicators)) {
      a.indicators.forEach(function (it) { if (it && it.available === false) { missingIndicators.push(it.id); } });
    }
    return {
      raw: a,
      fid: firstDefined(a.fid, a.video_id, a.id, a.videoId),
      score: score,
      tierCode: tierCode,
      tier: tierCode ? tierOf(score != null ? score : TIERS[tierCode].min) : null,
      engine: firstDefined(a.engine, a.scorecard_engine, a.model_version ? 'v2' : null),
      modelVersion: firstDefined(a.model_version, a.modelVersion),
      archetype: archetype,
      archetypeLabel: firstDefined(a.archetype_label, archeObj.label, ARCHETYPE_NAMES[archetype]),
      intent: intent,
      intentLabel: firstDefined(a.intent_label, intentObj.label, INTENT_NAMES[intent]),
      mixed: mixed,
      secondary: secondary,
      secondaryLabel: firstDefined(a.archetype_secondary_label, secondary ? ARCHETYPE_NAMES[secondary] : null),
      dims: dims,
      dimsAvailable: dimsAvailable,
      factors: factors,
      indicators: indicators,
      missingIndicators: missingIndicators,
      coverage: coverage,
      confidence: confVal,
      flags: flags,
      mode: mode,
      weakest: lows.length ? { id: lows[0], score: dims[lows[0]] } : null,
      strongest: highs.length ? { id: highs[0], score: dims[highs[0]] } : null,
      timeline: a.stage_timeline || a.timeline || null
    };
  }

  /* ------------------------------------------------------------ 结论模板
     when 条件（全部满足才匹配）：
       tier:[...] / archetype:[...] / intent:[...] / dim:'D-B' / dimBelow:45 /
       scoreBelow / scoreAbove / coverageBelow / confidenceBelow / mixed:true /
       flag:'CODE' / missing:true
     make(ctx) 返回一句话结论；ctx 见 buildContext()
     specificity 由条件数量自动计算，越具体越优先；同分按 order。
     ================================================================ */
  var conclusions = [
    {
      id: 'tier_s_default', order: 10, when: { tier: ['S'] },
      make: function (c) {
        return '这条视频的综合导流力属于【' + TIERS.S.label + '】（DEI ' + fmt(c.score) + '，' + positionOf(c.score)
          + '）。可以当模板拆：重点看' + (c.strongest ? '「' + DIM_NAMES[c.strongest.id] + '」' + fmt(c.strongest.score) + ' 分' : '最强的维度')
          + '为什么强，把结构固化成自己的套路。';
      }
    },
    {
      id: 'tier_a_near_s', order: 20, when: { tier: ['A'], scoreAbove: 62 },
      make: function (c) {
        return '这条视频是【' + TIERS.A.label + '】（DEI ' + fmt(c.score) + '），离 S 档（≥' + THRESHOLDS.S
          + '）只差约 ' + fmt(TIERS.S.min - c.score) + ' 分；修掉最拖后腿的'
          + (c.weakest ? '「' + DIM_NAMES[c.weakest.id] + '」' : '那一维') + '就有机会进 S，不建议大改。';
      }
    },
    {
      id: 'tier_a_default', order: 21, when: { tier: ['A'] },
      make: function (c) {
        return '这条视频是【' + TIERS.A.label + '】（DEI ' + fmt(c.score) + '，' + positionOf(c.score)
          + '）：结构基本成立，把 1–2 个短板补上就能再上一档，重点看'
          + (c.weakest ? '「' + DIM_NAMES[c.weakest.id] + '」' + fmt(c.weakest.score) + ' 分' : '最低的维度') + '。';
      }
    },
    {
      id: 'tier_b_default', order: 22, when: { tier: ['B'] },
      make: function (c) {
        return '这条视频是【' + TIERS.B.label + '】（DEI ' + fmt(c.score) + '，' + positionOf(c.score)
          + '）：能跑但没有明显优势，属于「改一改就有效」的区间——先把导流链路（机制+进房指令）补扎实。';
      }
    },
    {
      id: 'tier_c_default', order: 23, when: { tier: ['C'] },
      make: function (c) {
        return '这条视频是【' + TIERS.C.label + '】（DEI ' + fmt(c.score) + '，' + positionOf(c.score)
          + '）：通常有一个明确短板在拖后腿'
          + (c.weakest ? '（最明显是「' + DIM_NAMES[c.weakest.id] + '」' + fmt(c.weakest.score) + ' 分）' : '')
          + '，先修这一处，别急着加量投放。';
      }
    },
    {
      id: 'tier_d_default', order: 24, when: { tier: ['D'] },
      make: function (c) {
        return '这条视频是【' + TIERS.D.label + '】（DEI ' + fmt(c.score) + '，' + positionOf(c.score)
          + '）：多半是结构性问题（导流链路断裂或证明缺失），按「证明→机制→进房」重搭比小修更快。';
      }
    },
    {
      id: 'k1_proof_weak', order: 40, when: { archetype: ['K1'], dim: 'D-B', dimBelow: 50 },
      make: function (c) {
        return '这是一条【K1 利益机制型】视频：机制很足，但证明偏弱、引流效率只有 ' + fmt(c.dims['D-B'])
          + ' 分——容易吸来只图便宜的人。先补 5–8 秒可验证的产品证据，再报福利。';
      }
    },
    {
      id: 'k1_proof_weak2', order: 41, when: { archetype: ['K1'] },
      make: function (c) {
        return '这是一条【K1 利益机制型】视频：机制是强项，常见漏点是「福利讲太多、产品证明太少」；'
          + '顺序换成「先证明、再报机制」，进房后的承接会更稳。';
      }
    },
    {
      id: 'k2_mech_weak', order: 42, when: { archetype: ['K2'] },
      make: function (c) {
        return '这是一条【K2 效果证明型】视频：证明是强项，缺的是「现在买/现在进直播间」的理由——'
          + '把 S3 机制补到 2 类以上、S4 给进房三件套，是性价比最高的改法。';
      }
    },
    {
      id: 'k3_default', order: 43, when: { archetype: ['K3'] },
      make: function (c) {
        return '这是一条【K3 教程演示型】视频：教程容易收藏、但导流意图偏弱——先把结论前置（前 3 秒给结果），'
          + '再把「完整版/选色答疑」搬进直播间，给一个进房理由。';
      }
    },
    {
      id: 'k4_default', order: 44, when: { archetype: ['K4'] },
      make: function (c) {
        return '这是一条【K4 剧情/情绪型】视频：流量可能不错，但产品证据容易被剧情盖住——'
          + '剧情高潮后 3 秒内切到产品证据与行动指令，否则看完只记住剧情。';
      }
    },
    {
      id: 'k5_default', order: 45, when: { archetype: ['K5'] },
      make: function (c) {
        return '这是一条【K5 真人种草型】视频：信任是强项，但「我用着好」还不算证据——'
          + '补具体色号/持妆时长/前后对比，再把「想要同款」转成明确的进房动作。';
      }
    },
    {
      id: 'k6_default', order: 46, when: { archetype: ['K6'] },
      make: function (c) {
        return '这是一条【K6 无口播纯画面型】视频：信息密度偏低——用 3 屏字幕把「人群 + 效果/参数 + 进房指令」说清，'
          + '否则观众看完了也不知道去哪。';
      }
    },
    {
      id: 'intent_c', order: 60, when: { intent: ['C'] },
      make: function (c) {
        return '这条视频目前【没有导流意图】（纯种草）：内容再好也难把人带进直播间——'
          + '结尾 3–5 秒补「进直播间 + 时间 + 专属福利」，是最直接、最值得先改的一处。';
      }
    },
    {
      id: 'intent_b1', order: 61, when: { intent: ['B1'] },
      make: function (c) {
        return '这条视频结尾引导的是【挂车】（B1）：有行动但没进直播间——补一句「进直播间报视频，多送 XX」，'
          + '把下单路径改到直播间，通常比只挂车更符合直播场景。';
      }
    },
    {
      id: 'intent_b2', order: 62, when: { intent: ['B2'] },
      make: function (c) {
        return '这条视频结尾引导的是【搜索/橱窗】（B2）：行动路径更长、流失更多——'
          + '优先改成「进直播间」，并给一个现在进房的理由（时间/专属福利）。';
      }
    },
    {
      id: 'intent_a_ok', order: 63, when: { intent: ['A'], tier: ['S', 'A'] },
      make: function (c) {
        return '这条视频的导流意图【A 强进房】已完整（有进房指令），保持住；接下来检查声画一致、'
          + '以及指令是不是只在最后 1 秒——开场 10 秒可埋一次轻引导。';
      }
    },
    {
      id: 'dim_da_low', order: 80, when: { dim: 'D-A', dimBelow: 45 },
      make: function (c) {
        return '最拖后腿的是【导流份额】（' + fmt(c.dims['D-A']) + ' 分）：观众看得出内容有吸引力，'
          + '但没有「非进直播间不可」的理由——补强「机制/证据 + 进房钩子」的组合，而不是继续加曝光。';
      }
    },
    {
      id: 'dim_db_low', order: 81, when: { dim: 'D-B', dimBelow: 45 },
      make: function (c) {
        return '最拖后腿的是【引流效率】（' + fmt(c.dims['D-B']) + ' 分）：看到的人不少，但真正进房的比例低——'
          + '常见原因是内容偏泛、缺少精准适配信息（人群/肤质/色号）和明确的进房理由。';
      }
    },
    {
      id: 'dim_dc_low', order: 82, when: { dim: 'D-C', dimBelow: 45 },
      make: function (c) {
        return '最拖后腿的是【规模与承接】（' + fmt(c.dims['D-C']) + ' 分）：要么引流规模不够，'
          + '要么人进房后没被接住——把机制、库存、时间与直播承接动作（预约/专属）说清楚。';
      }
    },
    {
      id: 'dim_dd_low', order: 83, when: { dim: 'D-D', dimBelow: 45 },
      make: function (c) {
        return '【流量能力】偏低（' + fmt(c.dims['D-D']) + ' 分）：主要影响「有没有被推出去」，'
          + '可以通过提升前 3 秒画面冲击与信息密度改善——但记住曝光不是导流，别把这条当唯一目标。';
      }
    },
    {
      id: 'dim_two_low', order: 84, when: { dim: 'D-B', dimBelow: 45, flag: 'TWO_LOW' },
      make: function (c) {
        return '【引流效率】和【规模与承接】同时偏低：说明「进房理由」和「直播承接」两头都需要补，'
          + '先改内容侧的进房三件套，再和直播团队对齐承接动作。';
      }
    },
    {
      id: 'coverage_low', order: 100, when: { coverageBelow: 0.75 },
      make: function (c) {
        return '这条视频的数据覆盖率只有 ' + fmt(c.coverage * 100, 0) + '%，结论置信度要打折——'
          + '先补齐缺失指标（如引流占比/承接质量），再决定要不要按这个分数做动作。';
      }
    },
    {
      id: 'confidence_low', order: 101, when: { confidenceBelow: 0.6 },
      make: function (c) {
        return '本次结论置信度偏低（' + fmt(c.confidence) + '）：方向可以看，但幅度别当真；'
          + '补齐实测数据或人工复核类别后再做投放决策。';
      }
    },
    {
      id: 'mixed_label', order: 102, when: { mixed: true },
      make: function (c) {
        return '类别判定是【双标签】（主类 ' + (c.archetype || '—') + ' + 副类 ' + (c.secondary || '—')
          + '）：建议以主类方向为主，副类只作参考；类别置信度已打折，必要时人工复核。';
      }
    },
    {
      id: 'missing_indicators', order: 103, when: { missing: true },
      make: function (c) {
        return '这条视频缺了 ' + (c.missingIndicators || []).join('、') + ' 等实测指标，对应维度用了内容代理——'
          + '结论只能表示「内容潜力」，补采数据后建议重算。';
      }
    },
    {
      id: 's_with_low_dim', order: 30, when: { tier: ['S'], dim: 'D-B', dimBelow: 55 },
      make: function (c) {
        return '虽然综合属于【标杆样板】，但【引流效率】只有 ' + fmt(c.dims['D-B'])
          + ' 分，说明「份额」可能靠大场/曝光撑起来——别只看总分，效率和承接才是能复制的部分。';
      }
    },
    {
      id: 'c_plus_intent_c', order: 70, when: { tier: ['C', 'D'], intent: ['C'] },
      make: function (c) {
        return '这条视频是【' + (TIERS[c.tierCode] ? TIERS[c.tierCode].label : '待提升') + '】且【没有导流意图】：'
          + '不是内容完全不行，而是链路断了——先把结尾 3–5 秒的进房三件套补上，再改内容细节。';
      }
    },
    {
      id: 'fallback_generic', order: 999, when: {},
      make: function (c) {
        return '这条视频当前为【' + (c.tier ? c.tier.label : '待评估') + '】（DEI ' + fmt(c.score)
          + '）：先补最弱的那一维，再检查结尾有没有把观众「送进直播间」。';
      }
    },
    {
      id: 'tier_b_near_a', order: 25, when: { tier: ['B'], scoreAbove: 52 },
      make: function (c) {
        return '这条视频是【' + TIERS.B.label + '】（DEI ' + fmt(c.score) + '），离 A 档只差约 '
          + fmt(TIERS.A.min - c.score) + ' 分：把最低那一维补到 60 分左右，就有机会上一档。';
      }
    },
    {
      id: 'tier_c_near_b', order: 26, when: { tier: ['C'], scoreAbove: 43 },
      make: function (c) {
        return '这条视频是【' + TIERS.C.label + '】（DEI ' + fmt(c.score) + '），离 B 档只差约 '
          + fmt(TIERS.B.min - c.score) + ' 分——通常补一个 P0 点（进房指令或一段证明）就能回到及格线。';
      }
    },
    {
      id: 'a_weak_dc', order: 50, when: { tier: ['A'], dim: 'D-C', dimBelow: 50 },
      make: function (c) {
        return 'A 档里比较可惜的是【规模与承接】只有 ' + fmt(c.dims['D-C']) + ' 分：'
          + '内容把人带进来了，但直播间接得不够稳——把机制/时间/预约说清楚，或和直播团队对齐承接动作。';
      }
    },
    {
      id: 's_balanced', order: 51, when: { tier: ['S'], dim: 'D-B' },
      make: function (c) {
        return '四维都比较均衡（其中【引流效率】' + fmt(c.dims['D-B']) + ' 分）：这类结构最值得固化成模板，'
          + '后续每条新视频都按这套「钩子→证明→机制→进房」复制，再小步做 A/B。';
      }
    },
    {
      id: 'content_mode_note', order: 110, when: { mode: 'content' },
      make: function (c) {
        return '按【内容评估口径】，这条视频属于' + (c.tier ? '【' + c.tier.label + '】' : '待评估')
          + '（潜力分 ' + fmt(c.score) + '）：只能说明内容结构有没有导流潜力，不是真实效果——'
          + '补上引流占比/进房效率等实测数据后建议重算。';
      }
    },
    {
      id: 'measured_mode_note', order: 111, when: { mode: 'measured' },
      make: function (c) {
        return '按【实测校准口径】，这条视频属于' + (c.tier ? '【' + c.tier.label + '】' : '待评估')
          + '（DEI ' + fmt(c.score) + '）：优先在同批次里做相对比较，别跨批次/跨品类直接比大小。';
      }
    },
    {
      id: 'd_low_coverage', order: 112, when: { tier: ['D'], coverageBelow: 0.75 },
      make: function (c) {
        return 'D 档但数据覆盖率只有 ' + fmt(c.coverage * 100, 0) + '%：先别急着推翻重做——'
          + '有可能只是缺数据导致「假低分」，补齐指标后再判断要不要重搭。';
      }
    },
    {
      id: 'intent_b_family', order: 64, when: { intent: ['B'] },
      make: function (c) {
        return '这条视频的导流意图是【B 弱进房】（挂车或搜索/橱窗）：有行动但没进直播间——'
          + '加一句「进直播间 + 时间 + 专属福利」，把路径缩短，通常是最快见效的改法。';
      }
    },
    {
      id: 'three_dims_low', order: 85, when: { flag: 'THREE_LOW' },
      make: function (c) {
        return '四个维度里有 3 个偏低：说明问题不在某一个细节，而是导流链路不完整——'
          + '按「S2 证明 → S3 机制 → S4 进房」整体重搭，比逐条修补更省时间。';
      }
    },
    /*__PLAIN_CONCLUSIONS_PART2__*/
  ];

  /* ------------------------------------------------------ analysis 上下文 */
  function buildContext(analysis) {
    var n = normalize(analysis);
    var c = {
      raw: n.raw, fid: n.fid, score: n.score, tierCode: n.tierCode, tier: n.tier,
      engine: n.engine, modelVersion: n.modelVersion, mode: n.mode,
      archetype: n.archetype, archetypeLabel: n.archetypeLabel,
      intent: n.intent, intentLabel: n.intentLabel,
      mixed: n.mixed, secondary: n.secondary, secondaryLabel: n.secondaryLabel,
      dims: n.dims, dimsAvailable: n.dimsAvailable,
      weakest: n.weakest, strongest: n.strongest,
      coverage: n.coverage, confidence: n.confidence,
      missingIndicators: n.missingIndicators, flags: n.flags.slice(),
      factors: n.factors, indicators: n.indicators, timeline: n.timeline
    };
    var lowCount = c.dimsAvailable.filter(function (d) { return c.dims[d] < 45; }).length;
    c.lowDimCount = lowCount;
    if (lowCount >= 3 && c.flags.indexOf('THREE_LOW') < 0) { c.flags.push('THREE_LOW'); }
    if (lowCount >= 2 && c.flags.indexOf('TWO_LOW') < 0) { c.flags.push('TWO_LOW'); }
    if (c.score != null && c.tier && c.tier.min != null) { c.gapToNextTier = c.tier.next ? c.tier.next.gap : null; }
    return c;
  }

  function templatePriority(t) {
    var w = t.when || {};
    if (w.dim) { return 10; }
    if (w.archetype) { return 20; }
    if (w.intent && (w.tier || w.flag || w.coverageBelow || w.dim)) { return 15; }
    if (w.intent) { return 30; }
    if (w.tier && (w.scoreAbove || w.coverageBelow)) { return 40; }
    if (w.tier) { return 50; }
    if (w.flag) { return 60; }
    if (w.coverageBelow || w.confidenceBelow || w.mixed !== undefined || w.missing === true) { return 65; }
    if (w.mode) { return 70; }
    return 999;
  }
  function countConditions(when) {
    if (!when) { return 0; }
    var n = 0;
    for (var k in when) { if (Object.prototype.hasOwnProperty.call(when, k)) { n++; } }
    return n;
  }
  function matchWhen(when, c) {
    if (!when) { return true; }
    if (when.tier) { if (!c.tierCode || when.tier.indexOf(c.tierCode) < 0) { return false; } }
    if (when.archetype) { if (!c.archetype || when.archetype.indexOf(c.archetype) < 0) { return false; } }
    if (when.intent) {
      if (!c.intent) { return false; }
      var fam = (c.intent === 'B1' || c.intent === 'B2') ? 'B' : c.intent;
      if (when.intent.indexOf(c.intent) < 0 && when.intent.indexOf(fam) < 0) { return false; }
    }
    if (when.mode) { if (c.mode !== when.mode) { return false; } }
    if (when.flag) { if (c.flags.indexOf(when.flag) < 0) { return false; } }
    if (when.mixed !== undefined) { if (!!c.mixed !== !!when.mixed) { return false; } }
    if (when.missing === true) { if (!c.missingIndicators || !c.missingIndicators.length) { return false; } }
    if (when.coverageBelow != null) {
      if (c.coverage == null || !(c.coverage < when.coverageBelow)) { return false; }
    }
    if (when.confidenceBelow != null) {
      if (c.confidence == null || !(c.confidence < when.confidenceBelow)) { return false; }
    }
    if (when.scoreAbove != null) { if (c.score == null || !(c.score > when.scoreAbove)) { return false; } }
    if (when.scoreBelow != null) { if (c.score == null || !(c.score < when.scoreBelow)) { return false; } }
    if (when.dim) {
      var dv = c.dims[when.dim];
      if (dv == null) { return false; }
      if (when.dimBelow != null && !(dv < when.dimBelow)) { return false; }
      if (when.dimAbove != null && !(dv > when.dimAbove)) { return false; }
    } else if (when.dimBelow != null || when.dimAbove != null) {
      return false;
    }
    return true;
  }

  /** 一句话结论：挑最匹配的模板（条件越多越优先），保证必有结果 */
  function conclusion(analysis) {
    var c = buildContext(analysis);
    var best = null, bestSpec = -1;
    conclusions.forEach(function (t) {
      if (!matchWhen(t.when, c)) { return; }
      var spec = countConditions(t.when);
      if (spec > bestSpec) { best = t; bestSpec = spec; return; }
      if (spec === bestSpec && best
        && templatePriority(t) < templatePriority(best)) { best = t; return; }
      if (spec === bestSpec && best && templatePriority(t) === templatePriority(best)
        && t.order < best.order) { best = t; }
    });
    if (!best) {
      conclusions.forEach(function (t) { if (t.id === 'fallback_generic') { best = t; } });
      if (!best) { best = conclusions[conclusions.length - 1]; }
    }
    var evidence = [];
    if (c.tierCode && c.score != null) {
      evidence.push({ key: 'dei', label: 'DEI 分档', text: 'DEI ' + fmt(c.score) + ' → ' + c.tierCode + ' ' + TIERS[c.tierCode].label });
    }
    if (c.weakest) {
      evidence.push({ key: 'weakest', label: '最弱维度', text: DIM_NAMES[c.weakest.id] + ' ' + fmt(c.weakest.score) + ' 分' });
    }
    if (c.intent) {
      evidence.push({ key: 'intent', label: '导流意图', text: (c.intentLabel || INTENT_NAMES[c.intent] || c.intent) });
    }
    if (c.coverage != null) {
      evidence.push({ key: 'coverage', label: '数据覆盖率', text: fmt(c.coverage * 100, 0) + '%' });
    }
    return {
      id: best.id, templateId: best.id, text: best.make(c), ctx: c,
      tier: c.tier, evidence: evidence
    };
  }

  /* --------------------------------------------------------- 「为什么」库 */
  var WHY = {
    dimensions: {
      'D-A': {
        name: '导流份额', glossId: 'dim_da',
        low: {
          title: '导流份额为什么低',
          plain: '观众能刷到、也能看完，但「为什么非要进这个直播间」没被说清楚。份额靠的是「内容 + 进房钩子」的组合，不只是内容好看。',
          pro: 'Z(D-A)=0.832·P(I1)+0.168·P(I9)；低分常伴随 CTA/机制缺失，或份额被大场稀释（分母效应）。'
        },
        mid: {
          title: '导流份额处于中位',
          plain: '内容有吸引力，但份额贡献只是中位水平：钩子和证据够用，进房理由还不够硬。',
          pro: '中位样本常见「四阶段都有、都不突出」；优先补 S3/S4 的进房组合，比继续优化钩子更有效。'
        },
        high: {
          title: '导流份额是强项',
          plain: '内容能持续把流量导进直播间。下一步要确认：份额是不是靠投放/大场撑起来的（看自然流量占比与付费占比）。',
          pro: '高份额 + 低自然占比时，DEI 可能高估内容贡献；报告应声明未观测投放混杂。'
        }
      },
      'D-B': {
        name: '引流效率', glossId: 'dim_db',
        low: {
          title: '引流效率为什么低',
          plain: '看到视频的人不少，真正进房的比例低：常见是内容偏泛人群、缺少精准适配信息，或没有明确的进房指令。',
          pro: 'D-B=0.314·P(I2)+0.686·P(I3)；I2 穿透率与份额负相关（样本内 r≈−0.83），不能把两者相加当同一构念。'
        },
        mid: {
          title: '引流效率处于中位',
          plain: '进房效率一般：内容能让人感兴趣，但「为什么现在进来」还差一句话。',
          pro: '补人群/肤质/色号适配（shade_or_fit）与进房三件套，通常比换钩子更能拉动 I3。'
        },
        high: {
          title: '引流效率是强项',
          plain: '内容承接很精准：看到的人大概率就是想买的人。保持这种「人群 + 效果 + 进房理由」的组合。',
          pro: 'I3 高说明内容进房效率好；注意它和 D-A 份额可能此消彼长（大场稀释），别只看单一维度。'
        }
      },
      'D-C': {
        name: '规模与承接', glossId: 'dim_dc',
        low: {
          title: '规模与承接为什么低',
          plain: '人可能来了，但没留住、没成交：这部分不全是视频的问题，要一起看直播承接、货盘与场次大小。',
          pro: 'D-C=0.451·I4+0.242·I5+0.242·I6+0.065·I8；I5 仅 24 条覆盖，缺失时该维以代理为主，结论要打折。'
        },
        mid: {
          title: '规模与承接处于中位',
          plain: '引流规模或承接质量有一项拖后腿：先把「机制、库存、时间、预约」说清楚，让直播间接得住。',
          pro: '机制/时间信息同时服务 S3 与 D-C；若 I5 缺失，优先补承接质量数据再判断。'
        },
        high: {
          title: '规模与承接是强项',
          plain: '人来了也能接住：规模、停留/转粉或成交效率至少有一项表现好。保持机制与直播节奏的配合。',
          pro: '注意 I6（RPM 类）受时长/体量混杂；高 D-C 也可能是场次红利，不等于内容可复制。'
        }
      },
      'D-D': {
        name: '流量能力', glossId: 'dim_dd',
        low: {
          title: '流量能力为什么低',
          plain: '视频没被平台推出去（曝光量低）。但这只是控制项：曝光低可以优化首帧/前 3 秒，别把它当唯一目标。',
          pro: 'D-D=I7 曝光 log10，权重仅 0.1096；I7 永远不是导流 Y；样本中曝光与导流弱相关。'
        },
        mid: {
          title: '流量能力处于中位',
          plain: '曝光量中位：不算被限流，也没有特别强的首帧吸引力。',
          pro: '提升方向：前 3 秒画面冲击 + 信息密度 + 明确人群；但不要把曝光当作导流效果指标。'
        },
        high: {
          title: '流量能力是强项',
          plain: '视频曝光能力很强，但这不代表导流好——曝光高只说明「被推出去」，还要看有没有把人带进直播间。',
          pro: '高 I7 + 低 I3 是典型的「有流量没承接」；优先补进房理由而不是继续追曝光。'
        }
      }
    },
    factors: {
      F1_hook: {
        name: '钩子力', glossId: 'factor_hook',
        low: { title: '钩子偏弱', plain: '前 3 秒没给出具体人群/具体问题/具体利益，观众没有停下来的理由。', pro: '钩子强度 <2 或 hook_type=其他弱关联；钩子主要影响曝光，不直接决定导流效率。' },
        mid: { title: '钩子够用', plain: '前 3 秒能让人停下来，但还可以更具体（点名人群 + 说清问题）。', pro: '钩子强度 2 分属「明确痛点/利益」；健康占比 5%–15%。' },
        high: { title: '钩子是强项', plain: '前 3 秒抓人，别在后面把优势浪费掉：紧接着要给证明。', pro: '钩子强度 3 分；注意钩子 >35% 会挤压产品段。' }
      },
      F2_proof: {
        name: '证明力', glossId: 'factor_proof',
        low: { title: '证明偏弱', plain: '只有「好用/绝了」这类形容词，没有让人亲眼看到证据：演示、对比、成分、具体数字都缺。', pro: '证明强度 <2；D-B 效率的关键内容杠杆；三类证据叠加（演示+对比+数字）最强。' },
        mid: { title: '证明够用', plain: '有部分证据，但还缺一个「亲眼看到」的时刻；补一次上脸/对比/测试即可。', pro: '证明强度 2 或演示/对比缺一项；提升到 3 能改善进房效率。' },
        high: { title: '证明是强项', plain: '证据扎实，观众容易信。保持可验证性，别堆不可核对的数字。', pro: '证明强度 3；注意证明也要与口播同步（v_text_consistency）。' }
      },
      F3_mechanism: {
        name: '机制力', glossId: 'factor_mechanism',
        low: { title: '机制偏弱', plain: '观众看完觉得好，但不知道「现在买有什么好处」——缺赠品、价格锚点、限时或保障。', pro: '机制强度 <2；K2 效果证明型常见短板；机制需与直播间实际一致（合规）。' },
        mid: { title: '机制够用', plain: '有一类购买理由，但还不够让人马上行动；补第二类机制（如价格锚点/试用保障）。', pro: '机制强度 2 分（双机制）；补到 3 需要多机制 + 真实紧迫/稀缺。' },
        high: { title: '机制是强项', plain: '购买理由足。但要确认产品证明配得上机制，否则容易吸来只图便宜的人。', pro: '机制强度 3；与 proof_strength≤1 组合时触发 benefit_led 风险。' }
      },
      F4_visual: {
        name: '画面力', glossId: 'factor_visual',
        low: { title: '画面偏弱', plain: '画面粗糙或产品看不清：暗、糊、杂、全程产品图、没有真人演示。', pro: 'F4 低常由 visual_quality_score≤1、product_visibility≤1、face_presence=0 导致；画面是信任门槛。' },
        mid: { title: '画面够用', plain: '画面能看，但还没到「精致」：打光/构图/产品特写还可以再优化。', pro: 'F4 中位；优先补关键证明时刻的产品特写与字幕，而不是全片重拍。' },
        high: { title: '画面是强项', plain: '画面干净、产品清楚，信任门槛过了。把画面优势用在证明时刻，而不是空镜。', pro: 'F4 高时注意别让价格贴片压过产品展示。' }
      },
      F5_structure: {
        name: '结构力', glossId: 'factor_structure',
        low: { title: '结构偏弱', plain: '四阶段缺段或顺序乱：可能缺机制/缺进房引导，或者卖点堆太多记不住。', pro: 'F5 低常对应 stage_completeness<3、v_text_consistency≤1、info_focus=0。' },
        mid: { title: '结构够用', plain: '四段基本都有，但每段不够聚焦；单点打透比堆卖点更有效。', pro: 'F5 中位；优先补 S3/S4 与声画一致。' },
        high: { title: '结构是强项', plain: '四段齐全、声画基本同步，把这种结构固化成模板。', pro: 'F5 高（≥80）；注意结构完整 ≠ 每段都有效，仍要看各段证据强度。' }
      }
    },
    archetypes: {
      K1: { focus: '机制很强、证明偏弱：补产品证据 + 明确进房指令，避免只吸薅羊毛人群。', gap: '最容易缺的是「可验证的产品证明」和「进房理由」。', next: '先补 5–8 秒证明，再报福利；结尾给进房三件套。' },
      K2: { focus: '证明力强、机制/进房可能弱：补购买理由与进房指令。', gap: '最容易缺的是「现在买/现在进直播间」的理由。', next: '补 2 类机制 + 进房三件套，别只靠效果证明。' },
      K3: { focus: '教程易收藏、导流偏弱：把教程结论前置并绑定直播福利。', gap: '最容易缺的是「为什么要进直播间」，以及前 3 秒的利益点。', next: '先给结果画面，再给步骤；完整版/选色答疑搬进直播间。' },
      K4: { focus: '流量爆发强、产品证明与机制弱：剧情要落到产品证据与行动。', gap: '最容易缺的是「剧情之后的产品落地」，看完不知道卖什么。', next: '剧情高潮后 3 秒切产品证据；结尾把情绪转成机制+进房。' },
      K5: { focus: '信任强、证据/机制中等：补可验证证明与明确行动。', gap: '最容易缺的是「可核对的具体信息」（色号/时长/对比）和强进房指令。', next: '补 1–2 个可验证证据；把「想要同款」转成进房动作+时间。' },
      K6: { focus: '画面/音乐驱动、信息密度低：加字幕信息层与字幕 CTA。', gap: '最容易缺的是「文字信息」：人群、参数、进房指令都没有承载。', next: '3 屏关键字幕 + 结尾 2 秒固定贴片（直播间入口/时间/福利）。' }
    },
    intents: {
      A: { focus: '强进房意图已完整：保持并检查声画一致，指令别只在最后 1 秒。', gap: '可能的短板是「进房理由不够具体」（时间/专属福利仍可加）。', next: '开场 10 秒埋一次轻引导，结尾再给强指令。' },
      B1: { focus: '弱进房-挂车：有行动但没进直播间。', gap: '缺的是「进房动作」与「进房专属福利」。', next: '把「左下角小黄车」改成「进直播间报视频，多送小样」这类路径。' },
      B2: { focus: '弱进房-搜索/橱窗：行动路径长、流失多。', gap: '缺的是「直接进房」的短路径与即时理由。', next: '优先改成「直播间见」+ 时间 + 专属福利。' },
      C: { focus: '无导流意图：内容再好也没有把人送进直播间。', gap: '缺的是最关键的 S4 进房三件套——这是导流链路断裂。', next: '结尾 3–5 秒补「进直播间 + 时间 + 专属福利」。' },
      B: { focus: '弱进房（挂车/搜索/橱窗）：有行动但没进直播间。', gap: '缺的是「进房动作」与「即时理由」。', next: '补进房指令 + 直播间专属福利 + 时间。' }
    },
    flags: {
      MISSING_INDICATORS: '部分指标未采集，对应维度用内容代理：分数只表示潜力，置信度已打折。',
      CALIBRATION_FROZEN: '权重/阈值为 v2.0.0-frozen 冻结版，可复算；但「内容→综合 DEI」仍是弱证据，不能宣称预测成交。',
      CLASS_WEIGHT_PRIOR_ONLY: '该类别（K3–K6）的类内权重为框架先验、未校准，建议用于解释与排序参考，不用于个体级强结论。',
      CLASS_LOW_CONFIDENCE: '类别判定置信度偏低（规则法/双标签）：建议方向可参考，请人工复核内容形态。',
      IS_LIVE_SLICE: '画面为直播现场/切片：只作标记，不单独分类；承接可能偏强，需单独看内容结构。',
      DEI_PROXY_ONLY: '当前 DEI 完全由内容代理构成：只解释内容导流潜力，不是实测效果。',
      TWO_LOW: '有两个维度同时偏低：问题可能不止一处，建议按 P0→P1 顺序改。',
      THREE_LOW: '有三个维度同时偏低：更像结构性缺口，建议整体重搭而不是逐条修补。'
    }
  };

  function levelOf(score, lowLine, midLine) {
    var s = num(score);
    if (s == null) { return 'unknown'; }
    if (s < (lowLine == null ? 45 : lowLine)) { return 'low'; }
    if (s < (midLine == null ? 60 : midLine)) { return 'mid'; }
    return 'high';
  }

  function whyDimension(dimId, score) {
    var d = WHY.dimensions[dimId];
    if (!d) { return null; }
    var s = num(score);
    var lv = levelOf(s);
    var block = lv === 'unknown' ? null : (d[lv] || d.mid);
    return {
      dimId: dimId, name: d.name, glossId: d.glossId, score: s,
      level: lv,
      levelLabel: { low: '偏低', mid: '中等', high: '较强', unknown: '暂无数据' }[lv],
      title: block ? block.title : d.name + '暂无数据',
      plain: block ? block.plain : '这一维没有可用指标，暂时无法判断；补齐数据后再看。',
      pro: block ? block.pro : '缺失指标不按 0 分处理；维度内按可用权重重新归一化，覆盖率不足会标低置信。',
      chain: block ? ('现象：' + d.name + ' ' + (s == null ? '—' : fmt(s)) + ' 分 → 为什么：' + block.plain + ' → 怎么办：见 L4 优化建议') : ''
    };
  }

  function whyFactor(factorId, score) {
    var f = WHY.factors[factorId];
    if (!f) { return null; }
    var s = num(score);
    var lv = levelOf(s, 50, 70);
    var block = lv === 'unknown' ? null : (f[lv] || f.mid);
    return {
      factorId: factorId, name: f.name, glossId: f.glossId, score: s,
      level: lv,
      levelLabel: { low: '偏低', mid: '中等', high: '较强', unknown: '暂无数据' }[lv],
      title: block ? block.title : f.name + '暂无数据',
      plain: block ? block.plain : '这个内容因子没有可用分。',
      pro: block ? block.pro : ''
    };
  }

  function whyArchetype(archetype) {
    var a = WHY.archetypes[archetype];
    if (!a) { return null; }
    return {
      archetype: archetype, label: ARCHETYPE_NAMES[archetype] || archetype,
      focus: a.focus, gap: a.gap, next: a.next, glossId: String(archetype || '').toLowerCase()
    };
  }

  function whyIntent(intent) {
    var i = WHY.intents[intent];
    if (!i) { return null; }
    return {
      intent: intent, label: INTENT_NAMES[intent] || intent,
      focus: i.focus, gap: i.gap, next: i.next,
      glossId: 'intent_' + String(intent || '').toLowerCase()
    };
  }

  /* -------------------------------------------------------------- 基准对比 */
  function compare(score) {
    var s = num(score);
    if (s == null) {
      return { ok: false, text: '暂无可比的 DEI 分数（数据不足或未评分）。', median: BENCHMARK.median, n: BENCHMARK.n };
    }
    var diff = round1(s - BENCHMARK.median);
    var dir = diff >= 0 ? '高' : '低';
    var text = '同类参考样本（n=' + BENCHMARK.n + '）：中位数约 ' + fmt(BENCHMARK.median)
      + ' 分、均值约 ' + fmt(BENCHMARK.mean) + ' 分；这条 ' + fmt(s) + ' 分，比中位' + dir + ' '
      + fmt(Math.abs(diff)) + ' 分，处于' + positionOf(s) + '。';
    if (s >= BENCHMARK.p80) { text += '已进入前 20%（≥' + fmt(BENCHMARK.p80) + '），属于标杆区间。'; }
    else if (s <= BENCHMARK.p20) { text += '低于后 20% 分界（' + fmt(BENCHMARK.p20) + '），建议先修结构性问题。'; }
    return {
      ok: true, score: s, median: BENCHMARK.median, mean: BENCHMARK.mean,
      diff: diff, dir: dir, position: positionOf(s), n: BENCHMARK.n,
      tier: tierOf(s), text: text
    };
  }

  /* --------------------------------------------------------------- 免责话术 */
  var DISCLAIMERS = [
    {
      id: 'base_measurement', contexts: ['default', 'l1', 'advice', 'narrate'],
      text: '本报告是「导流效果/内容结构」的诊断与排序，不是成交额、ROI 或 GMV 预测；成交还受货盘、主播、投放与场次影响。'
    },
    {
      id: 'base_tier', contexts: ['default', 'l1'],
      text: 'DEI 是 0–100 的综合测量分，分档是相对同类参考样本（n=35）的位置，不代表绝对能力或平台流量评级。'
    },
    {
      id: 'base_validation', contexts: ['default', 'benchmark', 'model'],
      text: '模型验证：E 批人工三档 pairwise 85.4%（含份额成分；去掉份额维度后 37.5%），「高 vs 中」区分较弱——分档用于排序与诊断，不用于个体级强结论。'
    },
    {
      id: 'base_paid', contexts: ['default', 'l1', 'measured'],
      text: '未观测投放（千川/随心推）会高估内容贡献；付费占比高时请结合投放数据解读。'
    },
    {
      id: 'content_proxy', contexts: ['content', 'advice', 'narrate'],
      text: '当前为内容评估口径（无实测指标）：DEI 只表示内容导流潜力，不代表真实效果；置信度已打折。'
    },
    {
      id: 'low_coverage', contexts: ['lowCoverage'],
      text: '数据覆盖率不足 0.75：缺失指标会降低置信度，建议补齐数据后复算，不要直接据此做投放决策。'
    },
    {
      id: 'advice_rewrite', contexts: ['advice'],
      text: '建议中的改写示例为原创示范，产品名/价格/赠品/活动时间需按实际情况替换并确认合规；预计提升区间是方向性估算，不是因果承诺。'
    },
    {
      id: 'no_absolute', contexts: ['default', 'advice'],
      text: '不得使用「保证/100%/必爆/稳赚」等绝对化表述；不得把穿透率、付费占比或曝光量当成导流效果。'
    },
    {
      id: 'class_low_conf', contexts: ['classLowConfidence', 'advice'],
      text: '类别判定置信度偏低（规则法/双标签）：建议方向可参考，但请人工复核内容形态后再执行。'
    },
    {
      id: 'ai_generated', contexts: ['ai', 'narrate'],
      text: 'AI 生成内容，供参考；关键结论请以结构化诊断与原始数据为准。'
    }
  ];

  /** 取免责话术：传 'l1' / ['advice','ai'] / analysis 对象 均可 */
  function disclaimer(input) {
    var contexts = [];
    if (typeof input === 'string') { contexts = [input]; }
    else if (isArr(input)) { contexts = input.slice(); }
    else if (input && typeof input === 'object') {
      var n = normalize(input);
      contexts = ['l1'];
      if (n.mode === 'content') { contexts.push('content'); }
      if (n.coverage != null && n.coverage < 0.75) { contexts.push('lowCoverage'); }
      var cls = (n.raw && n.raw.class) ? n.raw.class : {};
      if ((n.mixed && Number(n.mixed) === 1) || cls.status === 'low_confidence') { contexts.push('classLowConfidence'); }
    }
    if (!contexts.length) { contexts = ['default']; }
    var texts = [], ids = [];
    DISCLAIMERS.forEach(function (d) {
      var hit = d.contexts.indexOf('default') >= 0 || d.contexts.some(function (x) { return contexts.indexOf(x) >= 0; });
      if (hit && ids.indexOf(d.id) < 0) { ids.push(d.id); texts.push(d.text); }
    });
    return { ids: ids, texts: texts, brief: texts.slice(0, 2), combined: texts.join('\n') };
  }

  function fillTemplate(tpl, vars) {
    var v = vars || {};
    return String(tpl || '').replace(/\{(\w+)\}/g, function (m, key) {
      return v[key] == null ? '—' : String(v[key]);
    });
  }

  /** 指标 tooltip 用：术语解释 + 本视频值解释 + 同类位置 */
  function explainMetric(metricId, value, analysis) {
    var G = root.GLOSSARY;
    var tip = (G && G.tip) ? G.tip(metricId) : null;
    var s = num(value);
    var pos = s == null ? '' : positionOf(s);
    var vars = {
      value: s == null ? '—' : fmt(s), score: s == null ? '—' : fmt(s),
      position: pos, tier: '', tierLabel: '', pctText: pos ? '，' + pos : '',
      verdict: s == null ? '暂无数据' : pos + '，仅供参考',
      validText: s == null ? '数据不足' : '按冻结口径计算'
    };
    var text = tip && tip.readTemplate ? fillTemplate(tip.readTemplate, vars) : ('本视频该指标为 ' + fmt(s) + (pos ? '，' + pos : '') + '。');
    return {
      id: tip ? tip.id : metricId,
      metricId: metricId,
      name: tip ? tip.term : metricId,
      level: tip ? tip.level : 'basic',
      value: s,
      valueText: s == null ? '暂无数据' : fmt(s),
      position: pos,
      plain: tip ? tip.short : '',
      judgement: tip ? tip.judgement : '',
      analogy: tip ? tip.analogy : '',
      pro: tip ? tip.pro : '',
      text: text,
      related: tip ? tip.related.slice() : [],
      tooltip: tip
    };
  }

  /* ------------------------------------------------------- L1 通俗总结对象 */
  function confidenceInfo(v) {
    var n = num(v);
    if (n == null) { return { value: null, label: '未知', text: '置信度未提供。' }; }
    if (n >= 0.8) { return { value: round1(n), label: '高', text: '数据覆盖充分，结论可参考。' }; }
    if (n >= 0.6) { return { value: round1(n), label: '中', text: '方向可参考，幅度不要当真。' }; }
    return { value: round1(n), label: '低', text: '只作方向参考，建议补数据或人工复核。' };
  }
  function coverageText(coverage) {
    var c = num(coverage);
    if (c == null) { return '数据覆盖率未提供：结论可能不完整。'; }
    return '数据覆盖率 ' + fmt(c * 100, 0) + '%' + (c >= 0.75 ? '（≥75%，有效）' : '（<75%，置信度下降）');
  }

  function plainSummary(analysis) {
    var c = buildContext(analysis);
    var tier = c.tierCode ? TIERS[c.tierCode] : null;
    var hasAny = c.score != null || c.dimsAvailable.length > 0 || c.factors && Object.keys(c.factors).length > 0;
    if (!hasAny) {
      return {
        ok: false, version: VERSION, modelVersion: MODEL_VERSION,
        videoId: c.fid,
        error: '缺少 DEI/维度分数，无法生成通俗结论；请先完成评分或检查数据结构。',
        headline: '暂时没有足够数据给出结论：请先完成评分。',
        reasons: [], nextSteps: ['补齐指标后复算', '检查 DEI/维度字段是否传入'],
        disclaimers: disclaimer('default')
      };
    }
    var concl = conclusion(c.raw);
    var conf = confidenceInfo(c.confidence);
    var bench = compare(c.score);
    var reasons = [];

    if (c.score != null) {
      reasons.push({
        key: 'score', title: '综合位置',
        text: 'DEI ' + fmt(c.score) + '，在同类参考样本里属于' + positionOf(c.score)
          + (tier ? '（' + tier.oneLiner + '）' : '') + '。',
        evidence: { dei: c.score, tier: c.tierCode, position: positionOf(c.score) }
      });
    }
    if (c.strongest) {
      var sw = whyDimension(c.strongest.id, c.strongest.score);
      reasons.push({
        key: 'strongest', title: '最大亮点：' + DIM_NAMES[c.strongest.id],
        text: sw ? sw.plain : '这一维相对较强。',
        evidence: { dim: c.strongest.id, score: c.strongest.score }
      });
    }
    if (c.weakest) {
      var ww = whyDimension(c.weakest.id, c.weakest.score);
      reasons.push({
        key: 'weakest', title: '最拖后腿：' + DIM_NAMES[c.weakest.id],
        text: ww ? ww.plain : '这一维相对较弱。',
        evidence: { dim: c.weakest.id, score: c.weakest.score }
      });
    }
    if (!reasons.length && c.intent) {
      var iw = whyIntent(c.intent);
      if (iw) {
        reasons.push({ key: 'intent', title: '导流意图', text: iw.focus, evidence: { intent: c.intent } });
      }
    }
    var nextSteps = tier ? tier.advice.slice(0, 3) : ['先补齐数据', '先修最弱维度', '检查结尾进房指令'];
    if (c.weakest) {
      var weakTxt = '优先处理「' + DIM_NAMES[c.weakest.id] + '」：见 L4 优化建议里对应阶段的 P0/P1 卡。';
      if (nextSteps.indexOf(weakTxt) < 0) { nextSteps = [weakTxt].concat(nextSteps).slice(0, 4); }
    }
    var dataNotes = [];
    if (c.coverage != null) { dataNotes.push(coverageText(c.coverage)); }
    if (c.missingIndicators && c.missingIndicators.length) {
      dataNotes.push('缺失指标：' + c.missingIndicators.join('、') + '（对应维度用内容代理）。');
    }
    if (c.mixed) {
      dataNotes.push('类别为双标签（主类 ' + (c.archetype || '—') + ' + 副类 ' + (c.secondary || '—') + '），建议以主类方向为主。');
    }
    c.flags.forEach(function (f) {
      if (WHY.flags[f]) { dataNotes.push(WHY.flags[f]); }
    });
    var caliber = DEI_CALIBER[c.mode] || DEI_CALIBER.measured;
    var glossaryIds = uniq(
      ['dei', 'tier_' + String(c.tierCode || 'b').toLowerCase(), 'confidence']
        .concat(c.weakest ? [DIM_GLOSS[c.weakest.id]] : [])
        .concat(c.archetype ? [String(c.archetype).toLowerCase()] : [])
        .concat(c.intent ? ['intent_' + String(c.intent).toLowerCase()] : [])
    );
    var dis = disclaimer(c.raw);
    return {
      ok: true,
      generatedBy: 'template',
      version: VERSION,
      modelVersion: MODEL_VERSION,
      videoId: c.fid,
      engine: c.engine,
      caliber: {
        key: c.mode, label: caliber.label, short: caliber.short, note: caliber.note,
        glossId: caliber.glossId
      },
      dei: round1(c.score),
      tier: c.tierCode,
      tierLabel: tier ? tier.code + '-' + tier.label : null,
      modelTierLabel: tier ? tier.modelLabel : null,
      tierPosition: positionOf(c.score),
      headline: concl.text,
      conclusionId: concl.id,
      evidence: concl.evidence,
      verdict: tier ? {
        label: tier.label, oneLiner: tier.oneLiner, meaning: tier.meaning,
        advice: tier.advice.slice(), caution: tier.caution, notSay: tier.notSay.slice(), tone: tier.tone
      } : null,
      reasons: reasons.slice(0, 3),
      allReasons: reasons,
      strongest: c.strongest ? { id: c.strongest.id, name: DIM_NAMES[c.strongest.id], score: round1(c.strongest.score) } : null,
      weakest: c.weakest ? { id: c.weakest.id, name: DIM_NAMES[c.weakest.id], score: round1(c.weakest.score) } : null,
      dims: c.dims,
      benchmark: bench,
      benchmarkText: bench.text,
      data: {
        coverage: c.coverage, coverageText: coverageText(c.coverage),
        confidence: conf, missingIndicators: c.missingIndicators.slice(),
        flags: c.flags.slice(), mixed: c.mixed, secondary: c.secondary,
        archetype: c.archetype, archetypeLabel: c.archetypeLabel,
        intent: c.intent, intentLabel: c.intentLabel,
        notes: dataNotes
      },
      nextSteps: nextSteps,
      disclaimers: dis,
      glossaryIds: glossaryIds,
      tierSystemNote: TIER_SYSTEM_NOTE
    };
  }

  /** 给 DeepSeek narrate / 离线助手：精简、去标识、带口径与禁用话术的上下文 */
  function toPromptContext(analysis, advice) {
    var s = plainSummary(analysis);
    if (!s.ok) { return { ok: false, error: s.error }; }
    var c = buildContext(analysis);
    var G = root.GLOSSARY;
    var highlights = s.glossaryIds.map(function (id) {
      var t = G && G.tip ? G.tip(id) : null;
      return t ? { id: t.id, term: t.term, short: t.short } : { id: id };
    }).filter(Boolean);
    return {
      ok: true,
      task: '把导流短视频量化诊断翻译成商家/运营能懂的说明：先讲现象，再讲为什么，再讲怎么办；保留专业术语但每个术语第一次出现要用一句通俗话解释；不夸大、不承诺成交。',
      model: {
        name: 'daoliu-quant', version: MODEL_VERSION,
        caliber: s.caliber.label, thresholds: THRESHOLDS,
        benchmark: { n: BENCHMARK.n, median: BENCHMARK.median, mean: BENCHMARK.mean },
        tierLabels: { S: TIERS.S.label, A: TIERS.A.label, B: TIERS.B.label, C: TIERS.C.label, D: TIERS.D.label }
      },
      video: {
        fid: s.videoId,
        archetype: c.archetype, archetypeLabel: c.archetypeLabel,
        intent: c.intent, intentLabel: c.intentLabel,
        dei: s.dei, tier: s.tier, tierLabel: s.tierLabel, tierPosition: s.tierPosition,
        dims: c.dims, weakest: s.weakest, strongest: s.strongest,
        coverage: c.coverage, confidence: c.confidence
      },
      conclusion: s.headline,
      reasons: s.reasons.map(function (r) { return { title: r.title, text: r.text }; }),
      benchmarkText: s.benchmarkText,
      nextSteps: s.nextSteps,
      advice: (advice || []).slice(0, 10).map(function (a) {
        return {
          priority: a.priority, stage: a.stage, category: a.category, title: a.title,
          issue: a.issuePlain, howTo: a.howTo, rewrite: a.rewrite,
          why: a.why ? a.why.plain : '', expectedGain: a.expectedGain
        };
      }),
      glossaryHighlights: highlights,
      tone: [
        '称呼用「这条视频/你」，不要用「该样本/被评估对象」。',
        '每个术语（DEI、D-A、I2、CTA 等）第一次出现时用一句通俗话解释。',
        '给具体时间窗和可执行的台词/画面示例，不要只说「优化内容」。',
        '不确定的地方明确说「需要实测数据确认」，不要编造数字。'
      ],
      forbidden: [
        '保证/100%/必爆/稳赚/一定',
        '预测 GMV/ROI/成交额/直播间人数',
        '把穿透率、付费占比或曝光量当成导流效果',
        '制造焦虑（如「不投就完了」）或贬低商家'
      ],
      dataNotes: s.data.notes,
      disclaimers: s.disclaimers.texts
    };
  }

  /* -------------------------------------------------------------- 自检 */
  function validate() {
    var errors = [], warnings = [];
    var want = { S: '标杆样板', A: '值得投放', B: '及格线', C: '需要优化', D: '建议重做' };
    TIER_ORDER.forEach(function (code) {
      if (!TIERS[code]) { errors.push('缺少分档 ' + code); return; }
      if (TIERS[code].label !== want[code]) {
        errors.push('分档标签不符合用户要求：' + code + ' = ' + TIERS[code].label + '（应为 ' + want[code] + '）');
      }
    });
    if (conclusions.length < 20) { errors.push('一句话结论模板不足 20 条：' + conclusions.length); }
    var ids = {};
    conclusions.forEach(function (t) {
      if (ids[t.id]) { errors.push('结论模板 id 重复：' + t.id); }
      ids[t.id] = 1;
      if (typeof t.make !== 'function') { errors.push('结论模板缺 make()：' + t.id); }
    });
    if (DISCLAIMERS.length < 6) { errors.push('免责话术不足 6 条'); }
    ['D-A', 'D-B', 'D-C', 'D-D'].forEach(function (d) {
      if (!WHY.dimensions[d] || !WHY.dimensions[d].low) { errors.push('缺少维度解释：' + d); }
    });
    Object.keys(WHY.archetypes).forEach(function (k) {
      if (!ARCHETYPE_NAMES[k]) { warnings.push('类别解释未在名称表中：' + k); }
    });
    // 冒烟：空分析不应抛错
    try {
      var fake = { dei: { score: 55.81, tier: 'A', coverage: 1, mode: 'measured' }, archetype: 'K1', intent: 'B1', dims: { 'D-A': 71.2, 'D-B': 40.5, 'D-C': 42.3, 'D-D': 64.1 }, confidence: 0.98 };
      var sm = plainSummary(fake);
      if (!sm.ok || !sm.headline) { errors.push('plainSummary 冒烟测试失败'); }
      var cc = conclusion(fake);
      if (!cc.text) { errors.push('conclusion 冒烟测试失败'); }
      var cmp = compare(55.81);
      if (!cmp.text) { errors.push('compare 冒烟测试失败'); }
    } catch (e) {
      errors.push('冒烟测试抛错：' + e.message);
    }
    return {
      ok: errors.length === 0, errors: errors, warnings: warnings,
      stats: {
        conclusions: conclusions.length,
        disclaimers: DISCLAIMERS.length,
        tiers: TIER_ORDER.length,
        dims: Object.keys(WHY.dimensions).length,
        factors: Object.keys(WHY.factors).length,
        archetypes: Object.keys(WHY.archetypes).length,
        intents: Object.keys(WHY.intents).length
      },
      version: VERSION
    };
  }

  /* ==================================================================
     客户版适配（Round4）：客户默认文案去掉内部术语，保留 tooltip 进阶
     - customer.summary(analysis)：返回与 plainSummary 相同结构，但文案已客户化
     - customer.safeText(text)：内部术语→业务说法（幂等）
     - customer.audit(text)：扫描内部词（客户版默认不应出现）
     - customer.disclaimers()/tip(id)：客户版免责与 tooltip（进阶内容保留）
     ================================================================== */
  var CUSTOMER_JARGON = [
    { re: /\bformative(?:\s+index)?\b/gi, to: '综合打分' },
    { re: /熵权(?:\s*-\s*CRITIC)?/g, to: '综合评估' },
    { re: /\bCRITIC\b/g, to: '综合评估' },
    { re: /经验贝叶斯|贝叶斯收缩/g, to: '综合校准' },
    { re: /\bNIPALS(?:-PLS)?\b|\bPLS\b/g, to: '综合评估' },
    { re: /Q²|Q2/g, to: '稳定性检验' },
    { re: /金标/g, to: '人工核对样例' },
    { re: /指标池/g, to: '评估维度' },
    { re: /权重矩阵/g, to: '评估设置' },
    { re: /v?2\.0\.0(?:-frozen)?/g, to: '当前版本' },
    { re: /DEI_class|class_weights|prior_only|calibration_status/g, to: '' },
    { re: /多因子/g, to: '综合' },
    { re: /冻结(?:版)?/g, to: '固定' },
    { re: /口径/g, to: '说明' },
    { re: /权重/g, to: '评估占比' },
    { re: /阈值/g, to: '分档标准' },
    { re: /案例库/g, to: '参考样例' },
    { re: /\bskill\b/gi, to: '能力' },
    { re: /模型/g, to: '评估系统' },
    { re: /(?:（|\()\s*n\s*=\s*35\s*(?:）|\))/g, to: '' },
    { re: /\s*n\s*=\s*35/g, to: '' },
    { re: /E\s*批/g, to: '参考样例' },
    { re: /L1\s*(?:高置信)?样本|L1/g, to: '参考样例' }
  ];
  function customerSafeText(text) {
    var src = String(text == null ? '' : text);
    if (!src) { return src; }
    CUSTOMER_JARGON.forEach(function (r) { src = src.replace(r.re, r.to); });
    // 清理替换后的空括号与重复标点
    src = src.replace(/（\s*）/g, '').replace(/\(\s*\)/g, '')
      .replace(/[，,]{2,}/g, '，').replace(/[。]{2,}/g, '。')
      .replace(/；\s*；/g, '；').replace(/\s{2,}/g, ' ')
      .replace(/^[，。；\s]+/, '').replace(/[，、；\s]+$/, '');
    return src;
  }
  function customerAudit(text) {
    var src = String(text == null ? '' : text);
    var hits = [];
    var patterns = [
      { term: '模型', re: /模型/g }, { term: '案例库', re: /案例库/g }, { term: 'skill', re: /\bskill\b/gi },
      { term: '熵权', re: /熵权/g }, { term: 'PLS', re: /\bPLS\b/g }, { term: 'formative', re: /formative/gi },
      { term: '权重', re: /权重/g }, { term: '冻结', re: /冻结/g }, { term: 'v2.0.0', re: /v2\.0\.0/gi },
      { term: '多因子', re: /多因子/g }, { term: '金标', re: /金标/g }, { term: '贝叶斯', re: /贝叶斯/g }
    ];
    patterns.forEach(function (p) {
      var m;
      p.re.lastIndex = 0;
      while ((m = p.re.exec(src)) !== null) {
        hits.push({ term: p.term, index: m.index, matched: m[0] });
      }
    });
    return { ok: hits.length === 0, hits: hits };
  }
  var CUSTOMER_DISCLAIMERS = [
    { id: 'customer_01', text: '这份诊断帮你看内容和导流结构，不预测成交额、ROI 或 GMV；成交还受货盘、主播、投放和场次影响。' },
    { id: 'customer_02', text: '分档是这条视频在同类里的相对位置，不是平台流量评级，也不代表绝对能力。' },
    { id: 'customer_03', text: '未观测的投放会高估内容贡献；付费流量占比高时，请结合投放数据一起看。' },
    { id: 'customer_04', text: '建议里的改写示例请按你的实际产品替换；预计提升是方向性估算，不是承诺。' }
  ];
  function customerDisclaimers() {
    var texts = CUSTOMER_DISCLAIMERS.map(function (d) { return d.text; });
    return { ids: CUSTOMER_DISCLAIMERS.map(function (d) { return d.id; }), texts: texts, brief: texts.slice(0, 2), combined: texts.join('\n') };
  }
  var CUSTOMER = {
    mode: 'customer',
    safeText: customerSafeText,
    audit: customerAudit,
    disclaimers: customerDisclaimers,
    /**
     * 客户版 L1 总览：结构同 plainSummary，但默认文案去内部术语；
     * tooltip 仍可调 GLOSSARY.tip(id)（进阶内容保留）。
     */
    summary: function (analysis) {
      var base = plainSummary(analysis);
      if (!base || !base.ok) { return base; }
      var out = JSON.parse(JSON.stringify(base));
      out.mode = 'customer';
      out.customerFiltered = true;
      out.headline = customerSafeText(out.headline);
      out.reasons = (out.reasons || []).map(function (r) {
        return { key: r.key, title: customerSafeText(r.title), text: customerSafeText(r.text), evidence: r.evidence };
      });
      out.allReasons = (out.allReasons || []).map(function (r) {
        return { key: r.key, title: customerSafeText(r.title), text: customerSafeText(r.text), evidence: r.evidence };
      });
      out.benchmarkText = customerSafeText(out.benchmarkText);
      if (out.benchmark) { out.benchmark.text = customerSafeText(out.benchmark.text); }
      out.nextSteps = (out.nextSteps || []).map(customerSafeText).filter(Boolean);
      out.tierSystemNote = customerSafeText(out.tierSystemNote);
      if (out.verdict) {
        ['oneLiner', 'meaning', 'caution', 'tone'].forEach(function (k) {
          if (out.verdict[k]) { out.verdict[k] = customerSafeText(out.verdict[k]); }
        });
        out.verdict.advice = (out.verdict.advice || []).map(customerSafeText);
        out.verdict.notSay = (out.verdict.notSay || []).map(customerSafeText);
      }
      if (out.caliber) {
        out.caliber.short = customerSafeText(out.caliber.short);
        out.caliber.note = customerSafeText(out.caliber.note);
      }
      if (out.data) {
        out.data.notes = (out.data.notes || []).map(customerSafeText)
          .filter(function (n) { return n && customerAudit(n).ok && n.length >= 4; });
        if (!out.data.notes.length) { out.data.notes = [out.data.coverageText || '数据覆盖情况见分数旁说明。']; }
      }
      out.disclaimers = customerDisclaimers();
      out.glossaryIds = out.glossaryIds || [];
      return out;
    },
    /** 客户版 tooltip：保留进阶内容（内部术语只在进阶里出现） */
    tip: function (id) {
      var G = root.GLOSSARY;
      if (!G || !G.tip) { return null; }
      return G.tip(id, { includePro: true });
    }
  };

  /* 按模式取 summary：provider=服务商完整版；customer=客户版（默认客户） */
  function summaryFor(mode, analysis) {
    if (mode === 'provider') { return plainSummary(analysis); }
    return CUSTOMER.summary(analysis);
  }

  var PLAIN = {
    version: VERSION,
    modelVersion: MODEL_VERSION,
    updatedAt: UPDATED_AT,
    tiers: TIERS,
    tierOrder: TIER_ORDER,
    thresholds: THRESHOLDS,
    tierSystemNote: TIER_SYSTEM_NOTE,
    v1: V1,
    deiCaliber: DEI_CALIBER,
    benchmark: BENCHMARK,
    dimNames: DIM_NAMES,
    dimShort: DIM_SHORT,
    factorNames: FACTOR_NAMES,
    archetypeNames: ARCHETYPE_NAMES,
    intentNames: INTENT_NAMES,
    conclusions: conclusions,
    why: WHY,
    disclaimers: DISCLAIMERS,
    customer: CUSTOMER,
    summaryFor: summaryFor,
    tierCodeOf: tierCodeOf,
    tierOf: tierOf,
    tierLabel: tierLabel,
    positionOf: positionOf,
    normalize: normalize,
    buildContext: buildContext,
    conclusion: conclusion,
    whyDimension: whyDimension,
    whyFactor: whyFactor,
    whyArchetype: whyArchetype,
    whyIntent: whyIntent,
    compare: compare,
    disclaimer: disclaimer,
    fillTemplate: fillTemplate,
    explainMetric: explainMetric,
    plainSummary: plainSummary,
    toPromptContext: toPromptContext,
    validate: validate
  };

  return PLAIN;
});
