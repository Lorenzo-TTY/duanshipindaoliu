/* =============================================================================
   LIVEFLOW Quant Studio · Round4 脚本引擎（本地 fallback）
   - 输入 brief（量表答案）→ 可照拍脚本（meta/timeline/shots/materials/live_cta/
     predicted/compliance/variants），结构与 product-script 契约一致
   - 拍摄前评估（brief_bridge）：profile/class_candidates/intent/stage_strength/
     factors/predicted_v1/strengths/gaps/advice(≥5)/consistency_note
   - 若 window.SCRIPT.generate 已落盘，优先使用官方引擎
   ========================================================================== */
(function () {
  'use strict';
  var LF = (window.LF = window.LF || {});
  var C = (LF.script = LF.script || {});
  var T = {
    s: 0.80, hook: 0.80, visual: 0.20,
    v1Thresholds: { S: 80.3, A: 73.2, B: 67.4, C: 64.7 }
  };
  C.VERSION = 'fallback-1.0';

  /* ---------------- brief accessors ---------------- */
  function val(brief, qid) {
    if (!brief) return null;
    var mods = brief.modules || {};
    var m = String(qid).split('.')[0];
    var box = mods[m];
    if (box && box.answers && box.answers[qid]) return box.answers[qid].value;
    // fallback: flat answers
    if (brief.answers && brief.answers[qid] != null) return brief.answers[qid];
    return null;
  }
  function label(brief, qid) {
    var mods = (brief && brief.modules) || {};
    var m = String(qid).split('.')[0];
    var box = mods[m];
    if (box && box.answers && box.answers[qid]) return box.answers[qid].label || box.answers[qid].value;
    return val(brief, qid);
  }
  function arr(v) { if (v == null) return []; return Array.isArray(v) ? v : [v]; }
  function txt(v, fb) { return (v == null || v === '' || (typeof v === 'string' && v.indexOf('（未') === 0)) ? (fb || '') : String(v); }

  /* ---------------- profile & class/intent ---------------- */
  function buildProfile(brief) {
    var m1 = arr(val(brief, 'M1'))[0];
    var customCat = val(brief, 'M1.F1');
    var category = customCat ? ({ foundation: '粉底液', cushion: '气垫', concealer: '遮瑕', setting: '定妆' }[customCat] || '底妆') : '底妆';
    var materialsMap = { product: '产品特写', face: '真人使用', ba: '前后对比', ingredient: '成分质地特写', model: '模特场景' };
    var materials = arr(val(brief, 'M4')).filter(function (x) { return x !== 'none'; }).map(function (x) { return materialsMap[x] || x; });
    var offerTypes = arr(val(brief, 'M5')).filter(function (x) { return x !== 'none'; });
    var offerText = txt(val(brief, 'M5.F1'), '');
    var live = arr(val(brief, 'M6'))[0] || 'undecided';
    var liveMap = { live: 'live_now', scheduled: 'preview', undecided: 'undecided' };
    var shoot = arr(val(brief, 'M7'))[0] || 'face';
    var duration = arr(val(brief, 'M8'))[0];
    var audienceProblem = txt(val(brief, 'M2.F1'), '');
    var scene = arr(val(brief, 'M2.F2'))[0];
    var selling = txt(val(brief, 'M3.F1'), '持妆与遮瑕兼顾');
    var brand = (brief && brief.brand) || '';
    return {
      category: category, brand: brand,
      product: brand ? brand + ' ' + category : category,
      audience_problem: audienceProblem || '底妆常见痛点（卡粉/脱妆/色号不自然）',
      audience_scene: scene ? ({ commute: '通勤/上班', date: '约会/聚会', shoot: '拍照/出镜', daily: '日常' }[scene] || scene) : '日常',
      core_selling_point: selling,
      materials: materials,
      offer: { types: offerTypes, confirmed: offerTypes.length > 0, text: offerText, focus: arr(val(brief, 'M5.F2'))[0] || '' },
      live_link: liveMap[live] || 'undecided',
      live_time: txt(val(brief, 'M6.F1'), ''),
      shooting: { face: shoot === 'no_face' ? 'no_face' : (shoot === 'reuse' ? 'reuse' : 'solo'), raw: shoot, limits: shoot === 'limited' ? ['场地/道具受限'] : [] },
      duration_pref: duration || 'auto',
      update_note: txt(val(brief, 'M1.F2'), ''),
      extra_style: txt(val(brief, 'M8.F1'), ''),
      must_never: txt(val(brief, 'M8.F2'), '')
    };
  }

  function classCandidates(p) {
    var c = { K1: 0.18, K2: 0.18, K3: 0.12, K4: 0.1, K5: 0.15, K6: 0.07 };
    var offers = p.offer.types;
    var mats = p.materials;
    if (offers.length) { c.K1 += 0.3; c.K2 += 0.05; }
    if (mats.indexOf('前后对比') >= 0 || mats.indexOf('真人使用') >= 0) { c.K2 += 0.3; c.K5 += 0.05; }
    if (mats.indexOf('成分质地特写') >= 0) { c.K3 += 0.18; c.K2 += 0.05; }
    if (p.shooting.face === 'no_face') { c.K6 += 0.34; c.K1 -= 0.05; }
    if (p.core_selling_point && p.core_selling_point.length > 8) { c.K2 += 0.05; }
    var total = 0; Object.keys(c).forEach(function (k) { c[k] = Math.max(0.02, c[k]); total += c[k]; });
    Object.keys(c).forEach(function (k) { c[k] = c[k] / total; });
    return Object.keys(c).map(function (k) { return { K: k, prob: Math.round(c[k] * 100) / 100 }; }).sort(function (a, b) { return b.prob - a.prob; });
  }
  function intentOf(p) {
    if (p.live_link === 'live_now') return 'A';
    if (p.live_link === 'preview') return 'A';
    if (p.offer.types.length || p.live_link === 'undecided') return p.offer.types.length ? 'A' : 'B1';
    return 'A';
  }

  /* ---------------- stage / factors / predicted ---------------- */
  function computeStages(p) {
    var hook = 24, product = 30, proof = 26, cta = 18;
    var prob = p.audience_problem && p.audience_problem.length > 3;
    if (prob) hook += 22;
    if (p.offer.types.length) hook += 18;
    if (p.materials.indexOf('产品特写') >= 0) hook += 12;
    if (p.materials.indexOf('真人使用') >= 0) product += 15;
    if (p.core_selling_point && p.core_selling_point.length > 6) product += 20;
    if (p.materials.indexOf('前后对比') >= 0) proof += 26;
    if (p.materials.indexOf('真人使用') >= 0) proof += 16;
    if (p.materials.indexOf('成分质地特写') >= 0) proof += 12;
    if (p.offer.types.length) proof += 18;
    if (p.live_link === 'live_now' || p.live_time) cta += 26;
    if (p.offer.types.length) cta += 18;
    var dur = (function () { if (p.duration_pref === '60') return 60; if (p.duration_pref === 'auto') return 30; return Number(p.duration_pref) || 30; })();
    var clip = function (x) { return Math.max(0, Math.min(100, Math.round(x))); };
    return {
      S1_hook: clip(hook), S2_product: clip(product), S3_proof_mech: clip(proof), S4_cta: clip(cta),
      factors: {
        hook: clip(hook), pain: clip(hook * 0.85 + (prob ? 6 : 0)), proof: clip(proof * 0.9), mechanism: clip(proof * 0.95), cta: clip(cta)
      },
      duration: dur
    };
  }
  function predictedV1(st) {
    var shoot_quality = (st.S2_product * 0.45 + st.S3_proof_mech * 0.35 + st.S1_hook * 0.1 + st.S4_cta * 0.1);
    var score = Math.round(Math.max(0, Math.min(100, T.hook * st.factors.hook + T.visual * shoot_quality)));
    var grade = score >= T.v1Thresholds.S ? 'S' : score >= T.v1Thresholds.A ? 'A' : score >= T.v1Thresholds.B ? 'B' : score >= T.v1Thresholds.C ? 'C' : 'D';
    var plain = { S: '标杆样板', A: '值得投放', B: '及格线', C: '需要优化', D: '建议重做' }[grade];
    return { score: score, grade: grade, grade_label: grade + '-' + plain, confidence: 'low', basis: 'rule_mapping', plain: plain, note: '拍摄前按计划估算的内容侧评分，不是效果承诺；拍完后请上传成片做实测诊断。' };
  }

  /* ---------------- evaluation (brief_bridge) ---------------- */
  function strengthsGaps(p, st) {
    var strengths = [], gaps = [];
    if (st.factors.hook >= 60) strengths.push({ dim: 'hook', why: '开场有明确的问题/利益点，前 3 秒不容易被划走' });
    else gaps.push({ dim: 'hook', why: '开场缺少明确问题或利益前置，前 3 秒容易流失', severity: 'P0' });
    if (st.factors.proof >= 60) strengths.push({ dim: 'proof', why: '有可验证的证明素材（对比/真人/成分），S2 能立住' });
    else gaps.push({ dim: 'proof', why: '缺少可验证证明（前后对比/真人演示），容易只剩口号', severity: 'P0' });
    if (st.factors.mechanism >= 60) strengths.push({ dim: 'mechanism', why: '权益/机制信息完整，进房理由清楚' });
    else gaps.push({ dim: 'mechanism', why: '权益或机制不够具体（价格/赠品/时间/限量），进房理由弱', severity: 'P1' });
    if (st.factors.cta >= 60) strengths.push({ dim: 'cta', why: '直播状态与进房动作明确，CTA 完整' });
    else gaps.push({ dim: 'cta', why: '缺少明确的进房引导（直播中/预约时间/进房动作）', severity: 'P0' });
    if (p.shooting.face === 'no_face') gaps.push({ dim: 'visual', why: '不露脸需要用产品特写/手部试色/场景补足画面说服力', severity: 'P1' });
    if (!p.materials.length) gaps.push({ dim: 'proof', why: '暂无可用素材，建议先按「可拍方案」补拍产品特写与质地对比', severity: 'P0' });
    if (strengths.length < 2) strengths.push({ dim: 'structure', why: '分秒结构完整，按脚本拍即可保证四阶段齐全' });
    return { strengths: strengths.slice(0, 4), gaps: gaps };
  }
  function adviceFromGaps(p, gaps) {
    var G = {
      hook: { title: '3 秒钩子：先说问题/结果', plain: '现在开场是介绍产品，不是先给观众一个「关我什么事」的理由。', basis: 'S1 钩子强度偏低', fix: '前 3 秒直接说人群+痛点或结果反差，再用产品承接。', rewrite: '油皮下午 3 点就暗沉？先看我这张脸——8 小时后的对比。', why: '观众先关心自己，再关心产品。', stage: 'S1', category: '钩子' },
      proof: { title: '补一个可验证的证明镜头', plain: '只讲效果没有证据，观众会当成广告。', basis: 'S2 证明强度不足', fix: '5–8 秒上脸演示或前后对比，给一个具体数字（持妆时长/遮瑕度）。', rewrite: '左脸没上、右脸上了，同一盏灯，直接看遮瑕和持妆。', why: '看得见的证据比形容词更有说服力。', stage: 'S2', category: '产品介绍' },
      mechanism: { title: '把权益压成「三件套」', plain: '权益讲得散，观众记不住为什么现在进房。', basis: 'S3 机制/权益不够具体', fix: '价格锚点 + 到手清单 + 时间/限量，三句话说完；未确认的数字不要写。', rewrite: '直播价 89，拍一发六，只到今晚 24 点。', why: '具体 + 稀缺，才有「现在就得去」的理由。', stage: 'S3', category: 'CTA机制' },
      cta: { title: '结尾补明确的进房动作', plain: '结尾只说「去看看」，没有告诉观众去哪里、什么时候去。', basis: 'S4 CTA 缺失/偏弱', fix: '直播中：立即进房；预告：点关注+预约+开播时间；未定：关注+预约通用引导。', rewrite: '今晚 8 点开播，点关注+预约，开播我提醒你。', why: '没有指令就没有行动。', stage: 'S4', category: '引导话术' },
      visual: { title: '不露脸也能拍：画面补足', plain: '不露脸时如果只有产品摆拍，会显得单薄。', basis: '拍摄条件为不露脸', fix: '产品特写 + 手部试色 + 质地/纸巾测试 + 桌面场景，四类镜头轮换。', rewrite: '（画面）手部试色×2、纸巾按压×1、产品平铺×1，每 2–3 秒切一次。', why: '画面变化本身就是信息，能撑住完播。', stage: 'VIS', category: '画面' },
      structure: { title: '按四阶段排片', plain: '结构不齐时，观众不知道什么时候该做什么。', basis: 'S1–S4 完整性', fix: 'S1 钩子 → S2 产品证明 → S3 机制 → S4 CTA，每段 5–8 秒。', rewrite: '', why: '结构完整才不迷路。', stage: 'ALL', category: '结构' }
    };
    var items = [];
    gaps.forEach(function (g, i) {
      var tpl = G[g.dim] || G.structure;
      items.push(Object.assign({}, tpl, {
        id: 'PS-' + (i + 1), priority: g.severity || 'P1', title: tpl.title, plain: tpl.plain,
        basis: g.why, fix: tpl.fix, rewrite_example: tpl.rewrite, why_it_works: tpl.why,
        expected_gain_range: (g.severity === 'P0' ? '+6~12 分，低-中置信' : '+3~6 分，低-中置信'),
        confidence: '低-中（规则映射，方向性估算）', stage: tpl.stage, category: tpl.category, dimension_id: { hook: 'D-D', proof: 'D-B', mechanism: 'D-A', cta: 'D-A', visual: 'D-B', structure: 'D-C' }[g.dim] || ''
      }));
    });
    // ensure >=5
    ['hook', 'proof', 'mechanism', 'cta', 'structure'].forEach(function (k, i) {
      if (items.length >= 6) return;
      if (items.some(function (x) { return x.id === 'PS-' + (i + 1); })) return;
      var tpl = G[k];
      items.push({ id: 'PS-X' + i, priority: i === 0 ? 'P0' : 'P1', title: tpl.title, plain: tpl.plain, basis: tpl.basis, fix: tpl.fix, rewrite_example: tpl.rewrite, why_it_works: tpl.why, expected_gain_range: '+3~8 分，低-中置信', confidence: '低-中（规则映射）', stage: tpl.stage, category: tpl.category, dimension_id: '' });
    });
    return items.slice(0, 8);
  }
  function evaluate(brief, script) {
    var p = buildProfile(brief || {});
    var st = computeStages(p);
    var cand = classCandidates(p);
    var sg = strengthsGaps(p, st);
    var advice = adviceFromGaps(p, sg.gaps);
    var intent = intentOf(p);
    var pv = predictedV1(st);
    var missing = [];
    if (!p.audience_problem) missing.push('目标人群的具体问题');
    if (!p.core_selling_point) missing.push('核心卖点');
    if (!p.materials.length) missing.push('可拍素材');
    if (!p.offer.confirmed) missing.push('活动权益详情（可选，生成无数字版）');
    return {
      engine: 'brief_bridge_fallback_v1',
      source: script ? 'script+brief' : 'brief',
      profile: p,
      class_candidates: cand,
      class: { archetype: { id: cand[0].K, label: { K1: '利益机制型', K2: '效果证明型', K3: '教程演示型', K4: '剧情情绪型', K5: '真人种草型', K6: '无口播画面型' }[cand[0].K] || cand[0].K, confidence: cand[0].prob, secondary: cand[1] ? cand[1].K : '', mix: !!(cand[1] && cand[1].prob > 0.28) }, intent: { id: intent, label: intent === 'A' ? '强进房' : intent === 'B1' ? '弱进房-挂车' : '无明确意图', family: intent.slice(0, 1) } },
      intent: intent,
      stage_strength: { S1_hook: st.S1_hook, S2_product: st.S2_product, S3_proof_mech: st.S3_proof_mech, S4_cta: st.S4_cta },
      factors: [
        { id: 'F1_hook', name: '钩子力', score: st.factors.hook, level: st.factors.hook >= 70 ? '强' : st.factors.hook >= 50 ? '中' : '弱', plain: '前 3 秒抓人的能力' },
        { id: 'F2_pain', name: '痛点共鸣', score: st.factors.pain, level: st.factors.pain >= 70 ? '强' : st.factors.pain >= 50 ? '中' : '弱', plain: '说的是不是观众正烦的事' },
        { id: 'F3_proof', name: '证明力', score: st.factors.proof, level: st.factors.proof >= 70 ? '强' : st.factors.proof >= 50 ? '中' : '弱', plain: '有没有可验证的效果证据' },
        { id: 'F4_mechanism', name: '机制清晰', score: st.factors.mechanism, level: st.factors.mechanism >= 70 ? '强' : st.factors.mechanism >= 50 ? '中' : '弱', plain: '权益和机制说得清不清楚' },
        { id: 'F5_cta', name: 'CTA 明确', score: st.factors.cta, level: st.factors.cta >= 70 ? '强' : st.factors.cta >= 50 ? '中' : '弱', plain: '有没有明确让人进房' }
      ],
      dimensions: [
        { id: 'D-A', name: '导流份额', score: Math.round((st.factors.mechanism * 0.5 + st.factors.hook * 0.3 + st.factors.proof * 0.2)), plain: '预估进房占比潜力' },
        { id: 'D-B', name: '引流效率', score: Math.round((st.factors.proof * 0.45 + st.S2_product * 0.3 + st.factors.cta * 0.25)), plain: '看到的人里多少会进房' },
        { id: 'D-C', name: '规模与承接', score: Math.round((st.factors.mechanism * 0.4 + st.factors.proof * 0.3 + st.S2_product * 0.3)), plain: '带量与承接潜力' },
        { id: 'D-D', name: '流量能力', score: Math.round((st.factors.hook * 0.55 + st.S2_product * 0.25 + st.S4_cta * 0.2)), plain: '内容起量能力（参考项）' }
      ],
      predicted_v1: pv,
      content_score: { value: pv.score, grade: pv.grade, grade_label: pv.grade_label, tier_plain: pv.plain, note: pv.note },
      strengths: sg.strengths,
      weaknesses: sg.gaps,
      gaps: sg.gaps,
      advice: { items: advice, groups: { P0: advice.filter(function (a) { return a.priority === 'P0'; }), P1: advice.filter(function (a) { return a.priority === 'P1'; }), P2: advice.filter(function (a) { return a.priority === 'P2'; }) } },
      confidence: { value: 0.5, label: 'low', note: '基于计划内容的规则映射，不是实测' },
      missing_info: missing,
      caliber_note: '拍摄前评估基于「计划内容」；拍摄后诊断基于「实际视频」。两者同维度、同建议口径，可对读但不要求分数相同。',
      consistency_note: '拍摄前评估基于计划；拍摄后诊断基于实际视频；两者维度/建议口径一致，可对读。',
      next_steps: ['按建议生成/修改脚本', '拍完上传视频做实测诊断，与预测对照']
    };
  }
  C.evaluate = evaluate;

  /* ---------------- compliance ---------------- */
  function complianceOf(lines) {
    var hits = [];
    if (window.COMPLIANCE && typeof window.COMPLIANCE.checkText === 'function') {
      lines.forEach(function (t) {
        try {
          var r = window.COMPLIANCE.checkText(t, { source: 'script' });
          if (r && r.hits && r.hits.length) hits = hits.concat(r.hits.map(function (h) { return Object.assign({ text: t }, h); }));
        } catch (e) { /* noop */ }
      });
    } else {
      var BAD = [['100%', '绝对化'], ['永久', '绝对化'], ['保证', '承诺'], ['最', '绝对化'], ['第一', '绝对化'], ['治疗', '医疗功效']];
      lines.forEach(function (t) { BAD.forEach(function (b) { if (String(t).indexOf(b[0]) >= 0) hits.push({ term: b[0], category: b[1], severity: 'caution', text: t }); }); });
    }
    return {
      passed: hits.filter(function (h) { return h.severity === 'block'; }).length === 0,
      banned_hits: hits.filter(function (h) { return h.category === '禁用词' || h.category === 'banned'; }),
      exaggeration_hits: hits.filter(function (h) { return h.category === '夸大承诺' || h.severity === 'caution'; }),
      activity_number_hits: [], never_include_hits: [], must_include_missing: [],
      hits: hits.slice(0, 12),
      level: hits.some(function (h) { return h.severity === 'block'; }) ? 'block' : hits.length ? 'caution' : 'pass',
      disclaimers: ['脚本中的价格/赠品/时间需按实际活动确认后使用；不承诺效果与成交。', '不得使用绝对化、医疗功效或无法验证的表述。']
    };
  }

  /* ---------------- copy helpers ---------------- */
  function pickLine(p, stage, idx) {
    var copy = window.SCRIPT_COPY;
    try {
      if (copy && typeof copy.pick === 'function') {
        var line = copy.pick({ stage: stage, category: p.category, index: idx || 0 });
        if (line) return line;
      }
    } catch (e) { /* noop */ }
    var D = {
      S1: ['油皮下午 3 点就暗沉？先看这张脸。', '别再花冤枉钱买错粉底了。', '89 和 269 的粉底，差在哪？'],
      S2: ['左脸没上、右脸上了，同一盏灯直接看对比。', '上手给你们看质地：薄薄一层就能遮住。', '持妆 8 小时，纸巾按压给你们看。'],
      S3: ['专柜 269，今天直播价 89，拍一发六。', '只到今晚 24 点，库存有限。', '具体活动以直播间为准，先预约不亏。'],
      S4: ['今晚 8 点开播，点关注+预约，开播我提醒你。', '点进直播间，报暗号再送一支。', '现在点关注，开播第一时间进来。']
    };
    var lines = D[stage] || D.S1;
    return lines[(idx || 0) % lines.length];
  }
  function subtitleOf(line) { var s = String(line || '').replace(/[，。！？、,.]/g, ''); return s.length > 12 ? s.slice(0, 12) : s; }
  function offerLine(p, withNumbers) {
    var o = p.offer;
    if (!withNumbers || !o.confirmed) return '具体活动以直播间为准，先点关注+预约不亏。';
    var focus = { price: '直播价最划算', gift: '今天赠品最多', bundle: '一次到手最全', limited: '限量限时' }[o.focus] || '权益很划算';
    return o.text ? (o.text.length > 40 ? o.text.slice(0, 40) : o.text) : focus + '，点进直播间看详情。';
  }

  /* ---------------- timeline / shots / materials / cta ---------------- */
  function buildTimeline(p, st, opts) {
    var dur = opts.duration === 60 ? 60 : (opts.duration === 30 ? 30 : st.duration);
    var noAct = !!opts.no_activity;
    var noFace = !!opts.no_face || p.shooting.face === 'no_face';
    var hasNumbers = !noAct && p.offer.confirmed;
    var shotSize = noFace ? '产品特写/手部中景' : '半身口播 + 面部特写';
    var stageDef = dur === 60 ? [
      { id: 'S1', name: '钩子', start: 0, end: 5, purpose: '3 秒抓住目标人群' },
      { id: 'S2', name: '产品与利益', start: 5, end: 18, purpose: '讲清产品与核心利益' },
      { id: 'S3', name: '证明与演示', start: 18, end: 38, purpose: '用画面证明效果' },
      { id: 'S4', name: '机制与权益', start: 38, end: 52, purpose: '给出立刻进房的理由' },
      { id: 'S5', name: '进房引导', start: 52, end: 60, purpose: '明确 CTA' }
    ] : [
      { id: 'S1', name: '钩子', start: 0, end: 3, purpose: '3 秒抓住目标人群' },
      { id: 'S2', name: '产品与利益', start: 3, end: 10, purpose: '讲清产品与核心利益' },
      { id: 'S3', name: '证明与演示', start: 10, end: 20, purpose: '用画面证明效果' },
      { id: 'S4', name: '机制与权益', start: 20, end: 28, purpose: '给出立刻进房的理由' },
      { id: 'S5', name: '进房引导', start: 28, end: dur, purpose: '明确 CTA' }
    ];
    var stageKeyMap = { S1: 'S1', S2: 'S2', S3: 'S3', S4: 'S3', S5: 'S4' };
    return stageDef.map(function (s, i) {
      var sk = stageKeyMap[s.id] || 'S1';
      var line;
      if (s.id === 'S1') line = pickLine(p, 'S1', 0);
      else if (s.id === 'S2') line = '这是' + p.product + '，主攻' + (p.audience_problem || '持妆遮瑕') + '；' + (p.core_selling_point || '薄涂也能遮');
      else if (s.id === 'S3') line = noFace ? '上手给你们看质地和遮瑕力，直接对比。' : pickLine(p, 'S2', 0);
      else if (s.id === 'S4') line = offerLine(p, hasNumbers);
      else line = p.live_link === 'live_now' ? '现在就点进直播间，我在里面等你。' : p.live_time ? p.live_time + '开播，点关注+预约，开播我提醒你。' : '先点关注+预约，开播第一时间进来。';
      var visual = s.id === 'S1'
        ? { shot_size: noFace ? '产品特写' : '面部特写', camera: '手机前置/稳定器', action: noFace ? '产品入镜 + 大字痛点字幕' : '人物入画，直视镜头说痛点', steps: [{ no: 1, desc: noFace ? '产品平放桌面推近' : '人物半身入画，手指痛点位置', duration_s: s.end - s.start, shot_size: noFace ? '特写' : '半身', camera: '固定' }], props: noFace ? ['产品', '纯色背景'] : ['产品', '补光灯'], subtitle: noFace ? '油皮暗沉？' : '3 秒看对比', frame_hint: '首帧大字 + 高反差' }
        : s.id === 'S2'
          ? { shot_size: '中景', camera: '侧面固定', action: '展示产品包装/质地/色号，口播卖点', steps: [{ no: 1, desc: '产品+手部展示', duration_s: s.end - s.start, shot_size: '中景', camera: '固定' }], props: ['产品', '质地板'], subtitle: subtitleOf(p.core_selling_point || '质地轻薄'), frame_hint: '产品占画面 1/2' }
          : s.id === 'S3'
            ? { shot_size: noFace ? '手部特写' : '面部特写', camera: '固定 + 推近', action: noFace ? '手部试色 + 纸巾按压' : '左右脸对比 / 上妆演示', steps: [{ no: 1, desc: noFace ? '手部试色' : '左右脸对比', duration_s: Math.round((s.end - s.start) / 2), shot_size: '特写', camera: '固定' }, { no: 2, desc: noFace ? '纸巾按压测试' : '持妆展示', duration_s: Math.round((s.end - s.start) / 2), shot_size: '特写', camera: '推近' }], props: noFace ? ['产品', '纸巾', '手模'] : ['产品', '化妆镜'], subtitle: '直接看对比', frame_hint: '前后对比留 2 秒稳定画面' }
            : s.id === 'S4'
              ? { shot_size: '中景 + 贴片', camera: '固定', action: '口播权益三件套，价格/赠品/时间贴片', steps: [{ no: 1, desc: '权益贴片 + 口播', duration_s: s.end - s.start, shot_size: '中景', camera: '固定' }], props: ['产品', '赠品摆件'], subtitle: '直播价 + 到手清单', frame_hint: '数字用大字幕，0.5 秒一个' }
              : { shot_size: '半身', camera: '固定', action: p.live_link === 'live_now' ? '手指直播间入口/口播立即进房' : '口播关注+预约+时间', steps: [{ no: 1, desc: 'CTA 口播 + 箭头指引', duration_s: s.end - s.start, shot_size: '半身', camera: '固定' }], props: ['手机/贴纸'], subtitle: p.live_link === 'live_now' ? '现在进直播间' : '点关注 + 预约', frame_hint: 'CTA 同时出现字幕与手势' };
      return {
        id: s.id, name: s.name, start: s.start, end: s.end, start_label: '0:' + (s.start < 10 ? '0' + s.start : s.start),
        purpose: s.purpose, visual: visual, voiceover: line, subtitle: subtitleOf(line),
        shooting_tips: s.id === 'S1' ? ['前 3 秒不要 logo 开场', '首帧大字 + 高反差画面'] : s.id === 'S3' ? ['自然光下拍对比', '关键帧停 2 秒'] : ['口播看镜头，语速 4–5 字/秒', '按分秒剪辑，别拖'],
        transition: i === 0 ? '硬切' : '硬切 + 0.2s 闪白', overlay: s.id === 'S4' ? ['价格贴片', '赠品清单'] : s.id === 'S5' ? ['关注/预约按钮贴纸'] : [],
        voiceover_chars: String(line).length, budget_chars: dur === 60 ? 260 : 150, key_points: [s.purpose]
      };
    });
  }
  function buildShots(timeline) {
    var shots = [], seq = 1;
    timeline.forEach(function (t) {
      (t.visual.steps || []).forEach(function (st) {
        shots.push({ seq: seq++, time: t.start + '–' + t.end + 's', segment: t.name, name: st.desc, desc: t.visual.action + '｜' + st.desc, duration_s: st.duration_s || 1, shot_size: st.shot_size, camera: st.camera, props: t.visual.props || [], person: t.visual.action.indexOf('人物') >= 0 || t.visual.shot_size.indexOf('半身') >= 0 ? '出镜' : '手部/产品', ai_fill: false, reuse: '可复用产品特写素材' });
      });
    });
    return shots.slice(0, 12);
  }
  function buildMaterials(p, opts) {
    var items = [];
    var map = { product: '产品实拍（包装/质地/色号）', face: '真人上脸演示', ba: '前后对比镜头', ingredient: '成分/质地特写', model: '模特/场景图' };
    p.materials.forEach(function (m) { items.push({ key: m, item: m, type: '视频/图片', required: true, available: true, status: '已有', fallback: '暂无→用同类产品特写替代，或只拍质地与包装', note: '' }); });
    if (!p.materials.length || opts.materials_limited) items.push({ key: 'product', item: '产品实拍（包装/质地/色号）', type: '视频/图片', required: true, available: false, status: '需补拍', fallback: '暂无→先用官方产品图 + 手写价格卡拍摄 3 个特写镜头', note: '最少 3 个特写：包装、质地、上手' });
    if (!items.some(function (x) { return x.item.indexOf('对比') >= 0; })) items.push({ key: 'ba', item: '前后对比镜头', type: '视频', required: false, available: false, status: '建议补拍', fallback: '暂无→用手部试色 + 纸巾按压替代证明', note: '有无对比会明显影响证明力' });
    if (p.shooting.face === 'no_face') items.push({ key: 'hand', item: '手部试色/纸巾测试素材', type: '视频', required: true, available: false, status: '需补拍', fallback: '暂无→用产品平铺 + 质地涂抹替代', note: '不露脸时靠手部与产品画面撑证明' });
    items.push({ key: 'bg', item: '干净背景（纯色/暖色桌面）', type: '场景', required: false, available: true, status: '已有', fallback: '暂无→找一面白墙/床单即可', note: '避免杂乱背景抢注意力' });
    return items;
  }
  function buildCta(p) {
    var live = p.live_link;
    var branch = live === 'live_now' ? 'live' : live === 'preview' ? 'scheduled' : 'undetermined';
    var lines = {
      live: ['现在就点进直播间，我在里面等你。', '进直播间报「' + (p.brand || '直播') + '」，再送一支正装。'],
      scheduled: [(p.live_time || '今晚') + '开播，点关注+预约，开播我提醒你。', '先预约，开播第一时间进来抢。'],
      undetermined: ['先点关注+预约，开播第一时间进来。', '具体时间以主页为准，点关注不迷路。']
    }[branch];
    return { status: live, branch_label: { live: '直播中：立即进房', scheduled: '预告：关注+预约', undetermined: '未定：通用关注引导' }[branch], active: { branch: branch, label: branch, lines: lines, overlay: branch === 'live' ? ['立即进房'] : ['关注+预约'], note: '' }, branches: { live: { label: '直播中', lines: lines }, scheduled: { label: '预告', lines: lines, when: p.live_time }, undetermined: { label: '未定', lines: lines } }, primary_line: lines[0], strategy: '结尾 3 秒明确动作 + 时间/权益，避免只挂车', compliance_notes: ['不承诺效果/成交', '价格与赠品以直播间为准'], numbers_used: p.offer.confirmed ? ['价格/赠品/时间来自 brief'] : [], activity_confirm_required: !p.offer.confirmed };
  }

  /* ---------------- generate ---------------- */
  function buildScript(brief, options) {
    options = options || {};
    var p = buildProfile(brief || {});
    var st = computeStages(p);
    var evalRes = evaluate(brief, null);
    var timeline = buildTimeline(p, st, options);
    var shots = buildShots(timeline);
    var materials = buildMaterials(p, options);
    var cta = buildCta(p);
    var lines = [];
    timeline.forEach(function (t) { lines.push(t.voiceover, t.subtitle); });
    var compliance = complianceOf(lines);
    var meta = {
      title: (p.product || '底妆') + '导流短视频 · ' + (options.duration === 60 ? '60 秒版' : '30 秒版'),
      goal: '引导进直播间', goal_id: 'enter_room',
      duration_s: options.duration === 60 ? 60 : 30, duration_label: (options.duration === 60 ? '60 秒' : '30 秒'),
      content_form: { id: evalRes.class_candidates[0].K, label: evalRes.class.archetype.label },
      intent: { id: evalRes.intent, label: evalRes.class.intent.label },
      difficulty: { level: materials.filter(function (m) { return m.status !== '已有'; }).length > 2 ? '中' : '低', score: 2, reasons: materials.filter(function (m) { return m.status !== '已有'; }).map(function (m) { return '需要：' + m.item; }) },
      production_time: { minutes: options.duration === 60 ? 120 : 70, label: options.duration === 60 ? '约 2 小时' : '约 1 小时' },
      category: p.category, product: p.product, audience: p.audience_problem, live_status: p.live_link, activity_status: p.offer.confirmed ? 'confirmed' : 'unconfirmed'
    };
    var script = {
      script_id: 'scr_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
      engine: 'fallback_template', source: 'frontend-fallback',
      meta: meta, brief_summary: { product: p.product, audience: p.audience_problem, selling_point: p.core_selling_point, materials: p.materials, live: p.live_link, offer_confirmed: p.offer.confirmed },
      timeline: timeline, shots: shots, materials_checklist: materials, live_cta: cta,
      predicted: { model_version: 'v1-plan-fallback', basis: 'rule_mapping', factors: evalRes.factors, content_score: evalRes.predicted_v1, band_label: evalRes.predicted_v1.grade_label, strengths: evalRes.strengths, weaknesses: evalRes.gaps, suggestions: evalRes.advice.items.slice(0, 6), disclaimer: '拍摄前按计划估算，非效果承诺；拍完请上传成片做实测诊断。' },
      evaluation: evalRes, compliance: compliance, variants: [], normalization: { defaults_applied: (brief && brief.defaults_applied) || [], issues: [] }, warnings: []
    };
    // variants
    var variants = [];
    variants.push(mkVar('v60', '60 秒版', options.duration !== 60, '信息更完整，适合预告/机制复杂', buildScript(brief, Object.assign({}, options, { duration: 60, _skipVariant: true })), '时长改为 60s，S3/S4 加长'));
    variants.push(mkVar('no_activity', '无活动数字版', !briefHadOffer(brief), '不写价格/赠品/时间，只做通用引导', buildScript(withNoActivity(brief), Object.assign({}, options, { _skipVariant: true })), '去掉所有活动数字与确认信息'));
    variants.push(mkVar('no_face', '不露脸版', true, '只拍产品/手部/场景，适合不出镜', buildScript(withNoFace(brief), Object.assign({}, options, { _skipVariant: true })), '镜头改为产品特写/手部；去掉人物出镜'));
    variants.push(mkVar('limited_materials', '素材有限版', true, '素材不足时的替代拍法', buildScript(brief, Object.assign({}, options, { materials_limited: true, _skipVariant: true })), '用替代镜头清单撑起证明段'));
    script.variants = variants;
    return script;
  }
  function mkVar(id, label, available, description, full, diff) {
    return { id: id, label: label, available: !!available, description: description, diff: [diff], timeline: full.timeline, live_cta: full.live_cta, compliance: full.compliance, predicted: full.predicted, meta: full.meta, shots: full.shots, materials_checklist: full.materials_checklist };
  }
  function briefHadOffer(brief) { var o = arr(val(brief, 'M5')); return o.length && o.indexOf('none') < 0; }
  function withNoActivity(brief) {
    var b = JSON.parse(JSON.stringify(brief || {}));
    var m5 = b.modules && b.modules.M5;
    if (m5 && m5.answers) { m5.answers.M5 = { value: 'none', label: '暂未确定', skipped: false }; delete m5.answers['M5.F1']; delete m5.answers['M5.F2']; }
    return b;
  }
  function withNoFace(brief) {
    var b = JSON.parse(JSON.stringify(brief || {}));
    var m7 = b.modules && b.modules.M7;
    if (m7 && m7.answers) { m7.answers.M7 = { value: 'no_face', label: '不露脸', skipped: false }; }
    return b;
  }
  C.generate = function (brief, options) {
    try {
      if (window.SCRIPT && typeof window.SCRIPT.generate === 'function') {
        var ext = window.SCRIPT.generate(brief, options || {});
        if (ext && ext.meta && ext.timeline) return ext;
      }
    } catch (e) { /* fallback */ }
    return buildScript(brief || {}, options || {});
  };
  C.buildProfile = buildProfile;
  C.computeStages = computeStages;
  C.staticAdvice = adviceFromGaps;
  C.complianceOf = complianceOf;
  C.version = C.VERSION;
})();
