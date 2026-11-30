/* =============================================================================
   LIVEFLOW Quant Studio · interactions.js
   UX content layer (plain language + glossary tooltips), advice library,
   motion helpers, lazy charts. Works standalone; upgrades automatically when
   product-ux-content (window.GLOSSARY / window.PLAIN / window.ADVICE) and
   product-motion (window.MOTION) deliver their modules.
   ========================================================================== */
(function () {
  'use strict';
  var LF = (window.LF = window.LF || {});
  var IA = (LF.interactions = LF.interactions || {});

  /* ================================================================ glossary */
  var G = {
    'DEI': { plain: '导流效果指数：把「能不能把人带进直播间」拆成 4 个方面打分再加权，0–100 分。', good: 'S≥67 标杆 / A≥55 值得投放 / B≥46 及格 / C≥38.5 待优化 / D 建议重做', analogy: '像体检报告的综合分：不是单一指标，而是多项加权。' },
    'v1分': { plain: '内容导流力评分：只看「钩子力 80% + 画面说服力 20%」，回答内容本身抓不抓人。', good: 'S≥80.3 / A≥73.2 / B≥67.4 / C≥64.7 / D<64.7', analogy: '像面试初筛：只看表达与形象两项。' },
    '导流份额': { plain: '这条短视频带来的进房，占直播间总进房的比例——这是本模型的最终目标（平台口径「视频XX%」）。', good: '越高越好；E 批基准中位数约 40%', analogy: '一家店 10 个客人里有几个是被门口海报吸引进来的。' },
    '引流效率': { plain: '看到视频的人里，有多少真的进了直播间（穿透/曝光进房效率）。', good: '与「份额」方向相反：份额高但穿透低可能是大场稀释', analogy: '传单发出去 100 张，几个人进门。' },
    '规模与承接': { plain: '视频能带多少量、直播间接不接得住（观看规模 / 停留 / 成交效率）。', good: '结合账号体量看；单看数值易被大场混淆', analogy: '门口引流的人多不多 + 店里留得住多久。' },
    '流量能力': { plain: '内容本身的曝光/起量能力，只作控制维度，权重低（0.11），不是导流目标。', good: '高曝光不等于高导流；不要把播放量当导流效果', analogy: '广告牌被多少人看到 ≠ 多少人进店。' },
    'I1': { plain: '短视频引流占比：视频带来的进房 / 总进房（口径「视频XX%」）。', good: '主目标指标；批次内百分位越高越好' },
    'I2': { plain: '平台穿透率：视频曝光到进房的转化效率。', good: '与 I1 构念相反，权重被硬约束 ≤0.10；高份额低穿透=大场稀释' },
    'I3': { plain: '曝光进房效率：每千次曝光带来多少进房。', good: '效率维度主指标，越高越好' },
    'I4': { plain: '引流观看规模：视频带来的直播间观看量。', good: '与账号体量相关，看相对位置' },
    'I5': { plain: '承接质量：进房后的停留/互动质量。', good: '覆盖仅 24 条，参考意义有限' },
    'I6': { plain: '成交效率：RPM/UV/转化率的综合，受直播时长与账号体量混淆。', good: '权重低（≈0.053），只作参考' },
    'I7': { plain: '视频曝光量：内容起量能力。', good: '只作流量能力控制维度，不是导流 Y' },
    'I8': { plain: '视频引导成交增量：视频带来的额外成交（语义弱、样本 12 条）。', good: '权重约 0.014，证据弱' },
    'I9': { plain: '自然流量占比：非付费流量占视频曝光的比例。', good: '仅 E 批 12 条；调节方向为正但证据弱' },
    '分档': { plain: '把 DEI 换算成 5 档，方便直接判断：S 标杆样板 / A 值得投放 / B 及格线 / C 需要优化 / D 建议重做。', good: 'B 以上可投；C 先改；D 重做结构' },
    'coverage': { plain: '覆盖率：4 个维度里有多少有实测数据，够不够支撑可信的 DEI。', good: '≥75% 才给有效 DEI；越低越依赖内容代理' },
    '类内权重': { plain: '先判定这条视频属于哪种内容类型（K1–K6 × 意图），再用该类别的权重组合 4 个维度。', good: '类内差异温和；K3–K6 目前是框架先验' },
    '类别条件化': { plain: '不同内容形态（利益机制/效果证明/教程…）的 4 个维度重要性不同，权重会随类别调整。', good: 'K1/K2 有数据校准，其余先验' },
    '双标签': { plain: '一条视频可能同时属于两类内容形态（如 K1 利益机制 + K2 效果证明），按主 0.7 / 次 0.3 加权。', good: '实际启用 24/54 条' },
    '钩子力': { plain: '前 3 秒抓人的能力：画面冲击、反差、利益点或人群点名。', good: '≥70 算强；3 秒内没给继续看的理由就低了', analogy: '短视频的「前 3 秒是第一句话」，第一句没意思就划走。' },
    '证明力': { plain: '用演示/对比/成分/具体数字证明效果的能力。', good: '有上脸演示或前后对比 ≥70；只喊口号 ≤45' },
    '机制力': { plain: '把价格、赠品、机制讲清楚、说得让人想进房的能力。', good: '≥70 说明机制有吸引力且清楚' },
    '画面力': { plain: '画面质量与说服力：产品可见度、真人出镜、演示、字幕节奏。', good: '≥70 算好；画面乱/产品看不清会低' },
    '结构力': { plain: '内容结构完整度：钩子→产品→机制→CTA 是否齐全。', good: '四段齐全 ≥70' },
    'P0': { plain: '立改项：对导流影响最大、不改会明显漏人的问题。', good: '优先做完 P0 再考虑其他' },
    'P1': { plain: '提升项：能明显加分，但并非致命问题。', good: 'P0 完成后再做' },
    'P2': { plain: '加分项：锦上添花，时间充裕再做。', good: '有余力时做' },
    '真实Y': { plain: '真实结果：平台里这条视频对应的「视频XX%」或销量/份额数据。', good: '有真实 Y 才能验证模型排序；很多样本没有' },
    'L1主目标': { plain: '高可信样本：真实 Y 是「视频XX%」口径、可用于主拟合的 17 条。', good: 'L1 只有 17 条，结论要谨慎' },
    '平台穿透率': { plain: '平台曝光→进房的转化率，不是「视频占比」；B 批很多列其实是它。', good: '不是本模型的 Y，不能混用' },
    'RPM': { plain: '每分钟产出（Reach per Minute 口径），受直播时长与账号体量影响。', good: '只作成交效率参考' },
    'pairwise一致性': { plain: '金标排序一致性：两两比较里模型把「更好的那条」排对的百分比。', good: 'E 批 85.4%；相邻档 100%；高>中 56.2%（中高档不可分）' },
    '金标': { plain: '有真实结果可对照的样本（E 批 43–54 为视频引流占比金标）。', good: '金标只有 12 条，用于校准与验证' },
    '权重敏感性': { plain: '把权重上下调 20% 后 DEI 排序还稳不稳。', good: 'τ 0.75–1.00；越接近 1 越稳' },
    '口径审计': { plain: '核对每一列数据到底代表什么指标，避免把穿透率/付费占比当成导流目标。', good: '审计后只剩 17 条 L1 主目标' },
    '五批次': { plain: 'A/B/C/D/E 五个批次的样本；E 批是视频占比金标，D/B 有口径问题。', good: '主结论以 E 批为准' },
    '内容因子': { plain: '钩子/证明/机制/画面/结构 5 个内容侧打分，用于在实测指标缺失时做代理。', good: '只做代理，不等于实测效果' },
    'S1 钩子': { plain: '视频开头 0–6 秒：钩子与人群点名，决定人要不要继续看。', good: '前 3 秒给结果/反差/利益点' },
    'S2 产品': { plain: '产品介绍段：卖点、证明、适配人群。', good: '有演示/对比/成分证据' },
    'S3 机制': { plain: '机制/福利段：价格锚点、赠品、限量、时间窗。', good: '三件套一次说清' },
    'S4 引导': { plain: '结尾行动引导：是否明确让人进直播间/点关注/预约。', good: '有明确进房指令，不只是挂车' },
    '工具调用': { plain: 'DeepSeek 不只聊天，还能调用内置工具（分析/拆解/评分/查案例）再回答。', good: '轨迹里能看到调了哪些工具、入参和结果' },
    '离线模式': { plain: '没有配置 DeepSeek API Key 时，用本地规则 + 内置模型回答，核心分析仍可用。', good: '功能可用；回答不如 DeepSeek 灵活' },
    'DeepSeek': { plain: '大模型对话能力；用户自己的 API Key 通过本机后端代理调用。', good: 'Key 只存浏览器 localStorage，不落盘' },
    '敏感性': { plain: '权重上下浮动时结论会不会变；区间越窄越稳。', good: '±20% 内分档不变 = 稳' },
    '置信度': { plain: '这次判断的可信程度，取决于数据覆盖与类别判定把握。', good: 'high >0.8 / medium / low' },
    '类效应': { plain: '用该类别的权重算出的 DEI，与用全局权重算出的差。', good: '接近 0 说明类别权重差异温和' },
    '基准': { plain: '同类视频的平均表现，用来判断这条视频是偏高还是偏低。', good: '高于同类均值 = 相对优势' },
    '改写草稿': { plain: '把勾选的建议整理成可直接给编导/拍摄的改稿清单（时间窗+台词/画面）。', good: 'AI 生成时标注「供参考」' },
    '多因子': { plain: '不是单一指标定生死，而是多个方面加权综合。', good: '4 维度 9 指标' }
  };
  IA.G = (window.GLOSSARY && typeof window.GLOSSARY === 'object') ? window.GLOSSARY : G;
  // allow product-ux-content GLOSSARY (api object) or a plain dictionary
  function glossEntry(term) {
    var src = window.GLOSSARY;
    if (src && typeof src.get === 'function') {
      var t = null;
      try { t = src.get(term) || (src.getByTerm && src.getByTerm(term)); } catch (e) { t = null; }
      if (t) return { plain: t.short, good: t.judgement, analogy: t.analogy, pro: t.pro, term: t.term };
    }
    var e = (IA.G && IA.G[term]) || (IA.G && IA.G[String(term || '').toLowerCase()]);
    if (!e) return null;
    if (typeof e === 'string') return { plain: e, good: '', analogy: '' };
    return e;
  }
  IA.glossary = function () { return IA.G; };
  IA.glossEntry = glossEntry;
  IA.glossaryCount = function () {
    var src = window.GLOSSARY;
    if (src && (src.count || (src.terms && src.terms.length))) return src.count || src.terms.length;
    return Object.keys(G).length;
  };
  IA.hasGlossary = function () { return !!(window.GLOSSARY && typeof window.GLOSSARY.get === 'function'); };

  var TIER_PLAIN = {
    S: { name: '标杆样板', desc: '可直接投放并作为模板复用', color: 'var(--orange)' },
    A: { name: '值得投放', desc: '结构完整，有明确优势，可小预算测试放大', color: 'var(--cyan)' },
    B: { name: '及格线', desc: '能用但有明显漏点，先改 1–2 处再投', color: 'var(--blue)' },
    C: { name: '需要优化', desc: '结构性漏点较多，建议先改再投', color: 'var(--muted)' },
    D: { name: '建议重做', desc: '主要环节缺失，建议重构脚本', color: 'var(--purple)' }
  };
  try {
    var PT = window.PLAIN && (window.PLAIN.tiers || window.PLAIN.tier);
    if (PT) Object.keys(PT).forEach(function (k) {
      if (!TIER_PLAIN[k]) return;
      var t = PT[k];
      if (typeof t === 'string') { TIER_PLAIN[k] = Object.assign({}, TIER_PLAIN[k], { name: t }); return; }
      TIER_PLAIN[k] = Object.assign({}, TIER_PLAIN[k], { name: t.label || TIER_PLAIN[k].name, desc: t.oneLiner || t.meaning || TIER_PLAIN[k].desc, color: t.color || TIER_PLAIN[k].color });
    });
  } catch (e) { /* noop */ }
  IA.tierPlain = function (tier) { return TIER_PLAIN[tier] || { name: '—', desc: '暂无分档', color: 'var(--muted)' }; };
  // Round4 浅色 token：分档标签颜色统一走 --lf-tier-*-ink（provider 下 token 自动回深色）
  TIER_PLAIN.S.color = 'var(--lf-tier-s-ink, var(--orange))';
  TIER_PLAIN.A.color = 'var(--lf-tier-a-ink, var(--cyan))';
  TIER_PLAIN.B.color = 'var(--lf-tier-b-ink, var(--blue))';
  TIER_PLAIN.C.color = 'var(--lf-tier-c-ink, var(--muted))';
  TIER_PLAIN.D.color = 'var(--lf-tier-d-ink, var(--purple))';
  IA.hasPlain = function () { return !!(window.PLAIN && typeof window.PLAIN.plainSummary === 'function'); };

  var DIM_PLAIN = {
    'D-A': { name: '导流份额', plain: '视频带来的进房占比', short: '份额', icon: 'target' },
    'D-B': { name: '引流效率', plain: '看到视频的人有多少进房', short: '效率', icon: 'activity' },
    'D-C': { name: '规模与承接', plain: '带多少量、接不接得住', short: '承接', icon: 'layers' },
    'D-D': { name: '流量能力', plain: '内容起量能力（参考项）', short: '流量', icon: 'zap' }
  };
  IA.DIM_PLAIN = DIM_PLAIN;
  IA.dimPlain = function (id) { return DIM_PLAIN[id] || { name: id, plain: '', short: id }; };

  /* tooltip */
  var tipEl = null;
  function ensureTip() {
    if (tipEl) return tipEl;
    tipEl = document.createElement('div');
    tipEl.className = 'lf-tip';
    tipEl.setAttribute('role', 'tooltip');
    tipEl.id = 'lf-tip';
    document.body.appendChild(tipEl);
    return tipEl;
  }
  function tipHTML(term, value, extra) {
    var e = glossEntry(term);
    var title = (e && e.term) || term;
    var body = e ? e.plain : '暂无该术语的通俗解释。';
    var good = e && e.good ? e.good : '';
    var analogy = e && e.analogy ? e.analogy : '';
    var pro = e && e.pro ? e.pro : '';
    var valLine = '';
    if (value !== undefined && value !== null && value !== '') {
      valLine = '<div class="lf-tip-val"><b>本视频：</b>' + esc(String(value)) + (extra ? ' · ' + esc(extra) : '') + '</div>';
    } else if (extra) {
      valLine = '<div class="lf-tip-val"><b>解读：</b>' + esc(extra) + '</div>';
    }
    return '<div class="lf-tip-head">' + esc(title) + ' <span class="lf-tip-badge">通俗解释</span></div>' +
      '<div class="lf-tip-plain">' + esc(body) + '</div>' +
      (good ? '<div class="lf-tip-good"><b>多少算好：</b>' + esc(good) + '</div>' : '') +
      (analogy ? '<div class="lf-tip-analogy">' + esc(analogy) + '</div>' : '') + valLine +
      (pro ? '<details class="lf-tip-pro"><summary>进阶解释 / 为什么这样算</summary><div>' + esc(pro) + '</div></details>' : '');
  }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function positionTip(anchor) {
    var t = ensureTip();
    var r = anchor.getBoundingClientRect();
    var tw = t.offsetWidth, th = t.offsetHeight;
    var left = Math.min(window.innerWidth - tw - 10, Math.max(10, r.left + r.width / 2 - tw / 2));
    var top = r.bottom + 8;
    if (top + th > window.innerHeight - 8) top = r.top - th - 8;
    t.style.left = left + 'px';
    t.style.top = Math.max(8, top) + 'px';
  }
  function showTip(anchor, term, value, extra) {
    var t = ensureTip();
    t.innerHTML = tipHTML(term, value, extra);
    t.classList.add('show');
    anchor.setAttribute('aria-describedby', 'lf-tip');
    positionTip(anchor);
  }
  function hideTip() { if (tipEl) tipEl.classList.remove('show'); }

  IA.initTooltips = function () {
    if (IA._tooltipsBound) return;
    IA._tooltipsBound = true;
    var showFor = function (target) {
      var anchor = target && target.closest ? target.closest('[data-gloss],[data-glossary]') : null;
      if (!anchor) return false;
      var term = anchor.getAttribute('data-gloss') || anchor.getAttribute('data-glossary');
      var val = anchor.getAttribute('data-gloss-val');
      var extra = anchor.getAttribute('data-gloss-ctx');
      showTip(anchor, term, val, extra);
      return true;
    };
    var keyHandler = function (e) {
      if (e.key !== 'Escape') return;
      if (!tipEl || !tipEl.classList.contains('show')) return;
      // Esc closes the tooltip but keeps focus on the trigger word
      var anchor = document.activeElement && document.activeElement.closest ? document.activeElement.closest('[data-gloss],[data-glossary]') : null;
      hideTip();
      if (anchor) {
        anchor.setAttribute('aria-describedby', 'lf-tip');
        try { anchor.focus({ preventScroll: true }); } catch (err) { anchor.focus(); }
      }
      e.stopPropagation();
    };
    document.addEventListener('keydown', keyHandler);
    document.addEventListener('mouseover', function (e) { showFor(e.target); });
    document.addEventListener('mouseout', function (e) {
      if (e.target && e.target.closest && (e.target.closest('[data-gloss]') || e.target.closest('[data-glossary]'))) hideTip();
    });
    document.addEventListener('focusin', function (e) { showFor(e.target); });
    document.addEventListener('focusout', function () { hideTip(); });
    document.addEventListener('click', function (e) {
      // click = open/pin tooltip (touch + keyboard Enter/Space), blank area closes it
      var anchor = e.target && e.target.closest ? e.target.closest('[data-gloss],[data-glossary]') : null;
      if (anchor) { showFor(e.target); e.preventDefault(); }
      else hideTip();
    });
    window.addEventListener('scroll', function () { hideTip(); }, { passive: true });
  };

  /* ================================================================ plain language */
  function dimValueWord(dim, v) {
    if (v == null) return '缺少数据';
    var map = {
      'D-A': v >= 70 ? '份额表现好' : v >= 55 ? '份额中等偏上' : v >= 45 ? '份额一般' : '份额偏低',
      'D-B': v >= 70 ? '引流效率高' : v >= 55 ? '引流效率中等' : v >= 45 ? '引流效率一般' : '引流效率偏低',
      'D-C': v >= 70 ? '规模承接强' : v >= 55 ? '规模承接中等' : v >= 45 ? '规模承接一般' : '规模承接偏弱',
      'D-D': v >= 70 ? '起量能力强' : v >= 55 ? '起量能力中等' : v >= 45 ? '起量能力一般' : '起量能力偏弱'
    };
    return map[dim] || '';
  }
  IA.dimValueWord = dimValueWord;
  IA.explainDim = function (d) {
    if (!d) return '';
    var v = d.score != null ? Number(d.score) : null;
    return (DIM_PLAIN[d.id] || {}).plain + '：' + (v == null ? '暂无数据' : v.toFixed(1) + ' 分，' + dimValueWord(d.id, v));
  };

  /* build one-sentence plain conclusion */
  IA.plainConclusion = function (result) {
    try {
      if (window.PLAIN && typeof window.PLAIN.plainSummary === 'function') {
        var sm = window.PLAIN.plainSummary(result);
        if (sm && (sm.headline || sm.conclusion)) return sm.headline || sm.conclusion;
      }
    } catch (e) { /* fall through to local template */ }
    var dei = result.dei || {};
    var score = dei.score != null ? Number(dei.score) : null;
    var tier = dei.tier || 'B';
    var tp = IA.tierPlain(tier);
    var dims = (result.dimensions || []).filter(function (d) { return d.score != null; });
    var sorted = dims.slice().sort(function (a, b) { return a.score - b.score; });
    var weak = sorted[0], strong = sorted[sorted.length - 1];
    var arch = (result.class && result.class.archetype) || {};
    var intent = (result.class && result.class.intent) || {};
    var name = (LF.data.model && LF.data.model.arch_names && LF.data.model.arch_names[arch.primary]) || arch.label || '';
    var parts = [];
    if (score == null) return '本次没有拿到可用的综合分，先看下方分项诊断；建议补齐实测指标或加载完整样例。';
    parts.push('这条视频属于【' + tp.name + '】' + (score != null ? '（DEI ' + score.toFixed(1) + ' 分，' + tier + ' 档）' : '') + '，内容形态是「' + arch.primary + ' ' + name + '」、导流意图偏「' + (intent.label || intent.primary || '未判定') + '」。');
    if (strong && weak && strong.id !== weak.id) {
      parts.push('做得最好的是' + (DIM_PLAIN[strong.id] || {}).name + '（' + strong.score.toFixed(1) + ' 分），最大漏点在' + (DIM_PLAIN[weak.id] || {}).name + '（' + weak.score.toFixed(1) + ' 分）。');
    } else if (weak) {
      parts.push('最大漏点在' + (DIM_PLAIN[weak.id] || {}).name + '（' + weak.score.toFixed(1) + ' 分）。');
    }
    var firstAdv = (result.advice && result.advice.items || [])[0];
    if (firstAdv) parts.push('优先改：' + (firstAdv.issue || firstAdv.category || '按 L4 建议逐条修改') + '。');
    else parts.push('按下方 L4 建议逐条改，重点补结构漏点。');
    return parts.join(' ');
  };

  IA.tierMapHTML = function (tier) {
    var t = TIER_PLAIN;
    return ['S', 'A', 'B', 'C', 'D'].map(function (k) {
      var on = k === tier;
      return '<span class="tier-chip ' + (on ? 'on' : '') + '" style="--tc:' + t[k].color + '" title="' + t[k].name + '：' + t[k].desc + '">' +
        '<b>' + k + '</b>' + t[k].name + '</span>';
    }).join('');
  };

  /* benchmark from builtin samples */
  IA.benchmark = function (result) {
    var samples = (LF.data && LF.data.samples) || [];
    var arch = result.class && result.class.archetype && result.class.archetype.primary;
    var pool = samples.filter(function (s) { return s.Z && s.Z.share != null; });
    var same = pool.filter(function (s) { return s.archetype === arch; });
    var use = same.length >= 5 ? same : pool;
    var keys = ['share', 'efficiency', 'scale_capacity', 'traffic_ability'];
    var means = {};
    keys.forEach(function (k) {
      var vals = use.map(function (s) { return s.Z[k]; }).filter(function (v) { return v != null && !isNaN(v); });
      means[k] = vals.length ? vals.reduce(function (a, b) { return a + b; }, 0) / vals.length : null;
    });
    var deiVals = pool.map(function (s) { return s.dei; }).filter(function (v) { return v != null; });
    return {
      label: same.length >= 5 ? '同类均值（' + arch + '，n=' + same.length + '）' : '全部样本均值（n=' + pool.length + '）',
      n: same.length >= 5 ? same.length : pool.length,
      dims: means,
      dei: deiVals.length ? deiVals.reduce(function (a, b) { return a + b; }, 0) / deiVals.length : null
    };
  };

  /* ================================================================ advice library */
  var ADVICE_LIB = [
    {
      key: 'hook', stage: 'S1', category: '钩子', priority: 'P0',
      issue: '开场没有在 3 秒内给出继续看的理由',
      evidence: '前 3 秒是划走高峰；钩子力决定 70% 的留存',
      fix: '前 3 秒给「结果前置 + 反差」：先看效果/对比，再报价格；首帧大字给出结论。',
      before: '（开场）89 不是一瓶，89 也不是两瓶……',
      after: '（0–3s）先看这张脸：左脸 8 小时前 vs 右脸现在。为什么差这么多？',
      why: '观众划走只需要 1 秒；先给结果，才有资格讲机制。',
      impact: '钩子力 +10~18 分，带动 D-A/D-D 提升', confidence: '中'
    },
    {
      key: 'proof', stage: 'S2', category: '证明', priority: 'P0',
      issue: '只说「很好用」，缺少可验证的证明',
      evidence: '有上脸演示/前后对比的样本证明力显著更高',
      fix: '加 5–8 秒上脸演示或前后对比，给 1 个具体数字（持妆 24h / 遮瑕 3s）。',
      before: '一秒遮瑕提亮 3s，get 高级清透柔雾妆……',
      after: '（20–26s）左脸没上、右脸上了——同一盏灯，直接看遮瑕和持妆。',
      why: '具体证据降低「广告感」，让人相信进直播间不亏。',
      impact: '证明力 +12~20 分，D-B/D-C 提升', confidence: '中'
    },
    {
      key: 'mech', stage: 'S3', category: '机制', priority: 'P1',
      issue: '福利机制讲得散，没压成「三件套」',
      evidence: '价格锚点 + 赠品清单 + 限量/时间窗缺一不可',
      fix: '把机制压成 3 句：锚点价、一次到手清单、时间/库存限制；放在钩子之后、证明之前。',
      before: '今天下单一瓶粉底液到手一瓶粉底液送便携卸妆湿巾、试用装……',
      after: '（6–12s）专柜 269，今天 89；拍一发六，只到今晚 24 点。',
      why: '信息密度高 + 有稀缺感，观众才知道「现在进房」的必要性。',
      impact: '机制力 +8~15 分，提升进房转化', confidence: '中'
    },
    {
      key: 'cta', stage: 'S4', category: 'CTA', priority: 'P0',
      issue: '结尾没有明确让人进直播间，只说了「去拍」',
      evidence: '强进房意图需要口播/画面明确的导流指令',
      fix: '结尾 3 秒明确：今晚几点开播 + 点关注/预约 + 进房专属利益。',
      before: '粉底液不说了，赶紧去拍吧。',
      after: '（结尾）今晚 8 点开播，点关注+预约；进直播间报「卡姿兰」再送一支正装。',
      why: '没有指令就没有行动；强进房把「感兴趣」转成「到场」。',
      impact: 'D-A/D-C +6~12 分', confidence: '中'
    },
    {
      key: 'visual', stage: 'global', category: '画面', priority: 'P1',
      issue: '画面里贴片过多，产品/上脸被压住',
      evidence: '产品可见度与演示画面是证明力的载体',
      fix: '关键证明时刻让产品/上脸占画面 ≥1/2，价格贴片退到角标；关键帧留 2 秒稳定画面。',
      before: '全程大贴片 + 快速切镜',
      after: '讲效果时全屏上脸特写，报机制时才切回贴片。',
      why: '画面是「证据现场」；看不清产品，证据就不成立。',
      impact: '画面力 +8~14 分', confidence: '中'
    },
    {
      key: 'audience', stage: 'S2', category: '人群适配', priority: 'P1',
      issue: '没有告诉观众「你适不适合」，泛人群信息多',
      evidence: '越具体的人群适配，越能提高进房后的承接质量',
      fix: '补肤质/色号/场景对号入座：黄一白 01、自然白 02，油皮选持妆版。',
      before: '各种肤质都适合，谁用谁知道',
      after: '黄一白选 01、自然白选 02；油皮直接拿持妆版——按肤质对号入座。',
      why: '「说的就是我」才会进房；泛人群内容进房也难承接。',
      impact: 'D-B/D-C +6~10 分', confidence: '中'
    },
    {
      key: 'pace', stage: 'global', category: '节奏', priority: 'P2',
      issue: '中段信息密度下降，容易流失',
      evidence: '长镜头 + 重复话术会拉低完播与进房',
      fix: '每 3–5 秒给一个新信息点（画面变化/数字/反问），删掉重复口水话。',
      before: '（长段重复讲解）',
      after: '每 4 秒一个信息点：效果→成分→价格→赠品→时间。',
      why: '节奏快，划走前就给到下一个理由。',
      impact: '完播与进房效率小幅提升', confidence: '低'
    },
    {
      key: 'structure', stage: 'global', category: '结构', priority: 'P2',
      issue: '四阶段不齐：钩子/产品/机制/CTA 有缺失',
      evidence: '四阶段齐全的内容更容易承接直播',
      fix: '按 S1 钩子 → S2 产品证明 → S3 机制 → S4 CTA 重排；每段 5–8 秒。',
      before: '先讲产品再讲福利、结尾无引导',
      after: '反常识开场 → 上脸证明 → 机制三件套 → 明确进房指令。',
      why: '结构是「不迷路」的保证，观众知道什么时候该做什么。',
      impact: '整体 DEI +4~8 分', confidence: '中'
    },
    {
      key: 'subtitle', stage: 'global', category: '字幕', priority: 'P2',
      issue: '字幕信息密度不够，静音观看看不懂重点',
      evidence: '大量用户静音刷视频，字幕就是第二主播',
      fix: '关键结论用大字幕 + 高亮数字；字幕别超过两行，每行 ≤12 字。',
      before: '小字长句字幕',
      after: '大字「8 小时不暗沉」「拍一发六」逐条弹出。',
      why: '静音也能看懂，才可能点进直播间。',
      impact: '画面力/钩子力小幅提升', confidence: '低'
    },
    {
      key: 'price', stage: 'S3', category: '价格锚点', priority: 'P2',
      issue: '价格没有锚点，看不出便宜',
      evidence: '锚点价让优惠变得可感知',
      fix: '给对比锚点：专柜/日常价 vs 今天价，差价用大字标出。',
      before: '今天 89 到手',
      after: '专柜 269 → 今天 89，直接省 180。',
      why: '没有对比就没有「占便宜」的感觉。',
      impact: '机制力 +5~8 分', confidence: '中'
    }
  ];

  function mapItem(a, i, result) {
    var pr = a.priority || 'P2';
    var stage = a.stage && a.stage !== 'global' ? a.stage : (a.timeline_hint && /S[1-4]/.test(a.timeline_hint) ? a.timeline_hint.match(/S[1-4]/)[0] : 'global');
    var stageName = { S1: 'S1 钩子', S2: 'S2 产品', S3: 'S3 机制', S4: 'S4 引导', global: '全片' }[stage] || stage;
    var evidence = '';
    if (a.dimension_id) evidence = '依据：' + a.dimension_id + ' 维度偏低';
    else if (a.timeline_hint) evidence = '依据：' + a.timeline_hint + ' 阶段问题';
    else evidence = '依据：类别规则「' + (result.class && result.class.archetype ? result.class.archetype.primary : '') + '」';
    return {
      id: a.id || ('ADV-' + (i + 1)),
      priority: pr,
      stage: stage,
      stageName: stageName,
      category: a.category || '优化',
      issue: a.issue || '',
      evidence: evidence,
      fix: a.suggestion || a.fix || '',
      before: a.before || (result.input && result.input.stage_timeline ? ((result.input.stage_timeline.filter(function (t) { return t.stage === stage; })[0] || {}).text || '').slice(0, 60) : ''),
      after: a.rewrite_example || a.after || '',
      why: a.why || '按类别与该维度的经验规则：补齐短板能提升进房与承接。',
      impact: a.expected_gain || (a.impact || '预计提升该维度 5~10 分（框架估算）'),
      confidence: a.confidence || '中（规则/框架估算）',
      refCase: a.refCase || '43',
      source: 'skill'
    };
  }

  function mapExternalAdvice(a, i) {
    var stage = a.stage || 'ALL';
    var stageMap = { S1: 'S1 钩子', S2: 'S2 产品', S3: 'S3 机制', S4: 'S4 引导', VIS: '画面', ALL: '全片', global: '全片' };
    var stageName = a.stageLabel || stageMap[stage] || '全片';
    var howTo = a.howTo || {};
    var fixParts = [];
    if (howTo.window) fixParts.push('时间窗：' + howTo.window);
    if (howTo.visual) fixParts.push('画面：' + howTo.visual);
    if (howTo.script) fixParts.push('台词：' + howTo.script);
    var ev = a.evidence || {};
    var evText = ev.summary || (Array.isArray(ev.refs) ? ev.refs.join('；') : '');
    var eg = a.expectedGain || {};
    var impact = (eg.low != null && eg.high != null) ? ('预计 +' + eg.low + '~' + eg.high + (eg.unit || ' 分') + '（' + (eg.confidence || '中') + '）') : (a.impact || '预计 5~10 分（框架估算）');
    var why = (a.why && (a.why.plain || a.why.pro)) || a.why || '';
    var ref = (a.reference && a.reference.fid) || a.refCase || '43';
    return {
      id: a.id || ('EXT-' + i), priority: a.priority || 'P2', stage: (stage === 'ALL' || stage === 'VIS') ? 'global' : stage, stageName: stageName,
      category: a.category || '优化', issue: a.issuePlain || a.issue || a.title || '',
      evidence: evText || ('参考 ' + (a.dimensionId || '维度') + ' 诊断'),
      fix: fixParts.length ? fixParts.join('；') : (a.fix || a.suggestion || ''),
      before: (a.rewrite && a.rewrite.before) || a.before || '',
      after: (a.rewrite && a.rewrite.after) || a.after || '',
      why: why, impact: impact, confidence: (eg.confidence || a.confidence || '中') + '（建议库）',
      refCase: String(ref), source: 'advice-lib'
    };
  }

  IA.buildAdvice = function (result) {
    try {
      if (window.ADVICE && typeof window.ADVICE.buildAdvice === 'function') {
        var ext = window.ADVICE.buildAdvice(result, { min: 8, max: 12 });
        if (Array.isArray(ext) && ext.length >= 6) return ext.map(mapExternalAdvice);
      }
    } catch (e) { /* fall back to built-in library */ }
    return IA.buildAdviceFallback(result);
  };

  IA.buildAdviceFallback = function (result) {
    var base = ((result.advice && result.advice.items) || []).map(function (a, i) { return mapItem(a, i, result); });
    var have = {};
    base.forEach(function (a) { have[a.category] = true; });
    var dims = result.dimensions || [];
    var lowDim = dims.slice().sort(function (a, b) { return (a.score == null ? 99 : a.score) - (b.score == null ? 99 : b.score); })[0];
    var pool = ADVICE_LIB.slice();
    // bias library order by weak dimensions
    if (lowDim) {
      var bias = { 'D-A': ['mech', 'price', 'cta'], 'D-B': ['proof', 'audience'], 'D-C': ['cta', 'structure'], 'D-D': ['hook', 'visual', 'pace'] }[lowDim.id] || [];
      pool.sort(function (a, b) { return (bias.indexOf(b.key) >= 0 ? 1 : 0) - (bias.indexOf(a.key) >= 0 ? 1 : 0); });
    }
    pool.forEach(function (lib, i) {
      if (have[lib.category] && base.length >= 8) return;
      if (base.some(function (a) { return a.category === lib.category; })) return;
      base.push({
        id: 'LIB-' + lib.key, priority: lib.priority, stage: lib.stage,
        stageName: { S1: 'S1 钩子', S2: 'S2 产品', S3: 'S3 机制', S4: 'S4 引导', global: '全片' }[lib.stage],
        category: lib.category, issue: lib.issue, evidence: lib.evidence, fix: lib.fix,
        before: lib.before, after: lib.after, why: lib.why, impact: lib.impact,
        confidence: lib.confidence + '（建议库模板）', refCase: '43', source: 'library'
      });
    });
    // guarantee >=8
    var extra = ADVICE_LIB.filter(function (lib) {
      return !base.some(function (a) { return a.category === lib.category; });
    });
    var i2 = 0;
    while (base.length < 8 && extra.length) {
      var lib = extra.shift();
      base.push({
        id: 'LIB2-' + (++i2), priority: lib.priority, stage: lib.stage,
        stageName: { S1: 'S1 钩子', S2: 'S2 产品', S3: 'S3 机制', S4: 'S4 引导', global: '全片' }[lib.stage],
        category: lib.category, issue: lib.issue, evidence: lib.evidence, fix: lib.fix,
        before: lib.before, after: lib.after, why: lib.why, impact: lib.impact,
        confidence: lib.confidence + '（建议库模板）', refCase: '43', source: 'library'
      });
    }
    var order = { P0: 0, P1: 1, P2: 2 };
    base.sort(function (a, b) { return (order[a.priority] || 9) - (order[b.priority] || 9); });
    return base.slice(0, 12);
  };

  IA.draftText = function (selected, result) {
    var dei = result.dei || {};
    var cls = result.class || {};
    var lines = [
      '# 导流短视频改写草稿',
      '',
      '> 视频：' + (result.fid != null ? '#' + result.fid : '当前分析') + ' · 内容形态 ' + ((cls.archetype || {}).primary || '') + ' ' + ((cls.archetype || {}).label || '') +
      ' · DEI ' + (dei.score != null ? Number(dei.score).toFixed(2) : '—') + '（' + (dei.tier || '—') + ' 档）',
      '> 草稿由产品内规则/模板生成' + (LF.api.state.online && LF.api.state.deepseekEnabled ? '（可点「DeepSeek 生成」获取更自然的版本）' : '（未配置 DeepSeek，离线模板）'),
      '',
      '## 改造清单（' + selected.length + ' 条）',
      ''
    ];
    selected.forEach(function (a, i) {
      lines.push('### ' + (i + 1) + '. [' + a.priority + '] ' + a.stageName + ' · ' + a.category);
      lines.push('- 问题：' + a.issue);
      lines.push('- 改法：' + a.fix);
      if (a.before) lines.push('- 改前：' + a.before);
      if (a.after) lines.push('- 改后：' + a.after);
      if (a.why) lines.push('- 为什么有效：' + a.why);
      lines.push('- 预计影响：' + a.impact + '（置信度：' + a.confidence + '）');
      lines.push('');
    });
    lines.push('## 拍摄/剪辑执行顺序');
    lines.push('1. 先按 S1 钩子重拍/重剪开场 3 秒；');
    lines.push('2. 补 S2 上脸演示/前后对比 5–8 秒；');
    lines.push('3. 把机制三件套压成 3 句放 S3；');
    lines.push('4. 结尾 3 秒补直播间指令（时间+关注预约+专属利益）。');
    lines.push('');
    lines.push('> 免责声明：改写示例中的产品/价格/赠品/时间需客户确认；不得使用绝对化或违规表述；预计影响为框架估算，不是因果承诺。');
    return lines.join('\n');
  };

  /* ================================================================ motion helpers */
  IA.motionReady = function () { return window.MOTION || null; };
  IA.initMotion = function (root) {
    try { if (window.MOTION && typeof window.MOTION.init === 'function') { window.MOTION.init(root || document); return; } } catch (e) { /* noop */ }
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var scope = root || document;
    // reveal on scroll
    var items = scope.querySelectorAll('[data-reveal], .panel, .kpi, .stat-card, .case-card, .advice-card');
    if (reduce) { items.forEach(function (el) { el.classList.add('is-in'); }); return; }
    if (!('IntersectionObserver' in window)) { items.forEach(function (el) { el.classList.add('is-in'); }); return; }
    if (!IA._io) {
      IA._io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) { en.target.classList.add('is-in'); IA._io.unobserve(en.target); }
        });
      }, { rootMargin: '0px 0px -8% 0px', threshold: 0.05 });
    }
    items.forEach(function (el) {
      if (el.classList.contains('is-in')) return;
      el.classList.add('reveal');
      IA._io.observe(el);
    });
  };
  IA.stagger = function (selector, root) {
    var els = (root || document).querySelectorAll(selector);
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    els.forEach(function (el, i) {
      if (reduce) { el.style.opacity = 1; return; }
      el.style.animationDelay = Math.min(i * 45, 420) + 'ms';
      el.classList.add('stagger-in');
    });
  };
  IA.countUp = function (el, to, digits, duration) {
    if (!el) return;
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var isNum = !isNaN(Number(to));
    if (!isNum || reduce) { el.textContent = isNum ? Number(to).toFixed(digits == null ? 1 : digits) : String(to); return; }
    var t0 = null, from = 0, d = duration || 650;
    function step(ts) {
      if (!t0) t0 = ts;
      var p = Math.min(1, (ts - t0) / d);
      var ease = 1 - Math.pow(1 - p, 3);
      el.textContent = (from + (Number(to) - from) * ease).toFixed(digits == null ? 1 : digits);
      if (p < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  };
  IA.scrollToSection = function (id) {
    var el = document.getElementById(id);
    if (!el) return;
    var top = el.getBoundingClientRect().top + document.getElementById('view').scrollTop - 64;
    document.getElementById('view').scrollTo({ top: top, behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  };
  IA.lazyCharts = function () {
    // charts are cheap; draw after paint for smoothness
    requestAnimationFrame(function () { try { LF.charts.redrawAll(); } catch (e) { /* noop */ } });
  };

  IA.init = function () {
    IA.initTooltips();
    IA.initMotion(document);
  };
})();
