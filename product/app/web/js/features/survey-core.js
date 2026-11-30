/* =============================================================================
   LIVEFLOW Quant Studio · Round4 量表引擎（本地 fallback，与 survey_schema 同构）
   - 8 模块基础题 + 条件追问（≤6，每模块≤2，深度≤2），总屏 ≤14
   - 输出 brief（含 default/skip 标记与 branch_trace），可接 /api/survey/next
   - 官方 schema 落盘后（window.SURVEY_SCHEMA 或 js/content/survey/survey_schema.json）
     通过 LF.survey.adoptSchema() 接管；本文件只做兜底与渲染状态机
   ========================================================================== */
(function () {
  'use strict';
  var LF = (window.LF = window.LF || {});
  var S = (LF.survey = LF.survey || {});
  var LIMITS = { max_screens: 14, max_followups: 6, max_followups_per_module: 2, max_depth: 2, est_minutes: '2–3' };
  S.LIMITS = LIMITS;

  var MODULES = [
    { id: 'M1', title: '主推产品', intro: '这次要推什么？', icon: 'layers' },
    { id: 'M2', title: '目标人群', intro: '这条视频想打动谁？', icon: 'users' },
    { id: 'M3', title: '核心卖点', intro: '你最想让观众记住什么？', icon: 'spark' },
    { id: 'M4', title: '可拍素材', intro: '手上有什么能直接拍/用的？', icon: 'play' },
    { id: 'M5', title: '进房权益', intro: '直播间里有什么值得进来看的？', icon: 'award' },
    { id: 'M6', title: '直播衔接', intro: '直播现在是什么状态？', icon: 'activity' },
    { id: 'M7', title: '拍摄条件', intro: '你打算怎么拍？', icon: 'edit' },
    { id: 'M8', title: '其他要求', intro: '时长、风格、必须/禁止内容', icon: 'settings' }
  ];
  S.MODULES = MODULES;

  function opt(v, label, hint) { return { value: v, label: label, hint: hint || '' }; }

  var BASE = [
    {
      id: 'M1', module: 'M1', title: '这次主推什么产品？', type: 'single', required: true,
      why: '产品品类与价格带决定脚本的卖点表达、对比方式与合规边界。',
      options: [opt('library', '从我的产品库选（底妆类）', '系统已内置示例产品'), opt('custom', '自定义产品', '直接填写产品名/品类'), opt('update', '已有产品，但有资料更新', '如新色号/新价格'), opt('unsure', '暂不确定', '先按底妆通用模板生成')],
      default: 'unsure'
    },
    {
      id: 'M2', module: 'M2', title: '这条视频主要想打动谁？', type: 'single', required: true,
      why: '人群决定钩子怎么开口、证明给谁看，直接影响「说的就是我」的感觉。',
      options: [opt('existing', '已有人群画像（老客/会员）'), opt('specific', '想打特定人群（如油皮/黄黑皮/新手）'), opt('unsure', '还没想清楚')],
      default: 'unsure'
    },
    {
      id: 'M3', module: 'M3', title: '核心卖点怎么定？', type: 'single', required: true,
      why: '一条短视频只讲一个主卖点最有效；系统推荐会结合品类与人群给默认卖点。',
      options: [opt('recommend', '让系统按品类推荐', '推荐 1 个主卖点 + 2 个辅助点'), opt('mine', '我有想重点讲的卖点')],
      default: 'recommend'
    },
    {
      id: 'M4', module: 'M4', title: '手上可用的拍摄素材有哪些？', type: 'multi', required: false,
      why: '素材决定 S2 证明段能不能成立；没有素材时系统会给「可替代拍法」。',
      options: [opt('product', '产品实拍'), opt('face', '真人上脸演示'), opt('ba', '前后对比'), opt('ingredient', '成分/质地特写'), opt('model', '模特/场景图'), opt('none', '暂时没有素材')],
      default: ['product']
    },
    {
      id: 'M5', module: 'M5', title: '直播间有哪些进房权益？', type: 'multi', required: false,
      why: '权益决定 S3 机制段与 S4 进房引导怎么讲；没有明确权益时生成不含数字的通用版。',
      options: [opt('price', '直播价/专属价'), opt('gift', '赠品/加赠'), opt('bundle', '套装/组合'), opt('discount', '满减/优惠券'), opt('limited', '限量/限时'), opt('none', '暂未确定', '生成不含数字的版本')],
      default: ['none']
    },
    {
      id: 'M6', module: 'M6', title: '直播现在是什么状态？', type: 'single', required: true,
      why: '直播中/预告/未定决定进房引导话术：立即进房、预约时间还是通用引导。',
      options: [opt('live', '正在直播中', 'CTA：立即进房'), opt('scheduled', '预告（稍后开播）', 'CTA：点关注+预约'), opt('undecided', '还没定')],
      default: 'undecided'
    },
    {
      id: 'M7', module: 'M7', title: '拍摄条件如何？', type: 'single', required: true,
      why: '出镜/不露脸决定镜头清单与拍摄难度；不露脸时给手部/产品/场景替代方案。',
      options: [opt('face', '真人出镜（口播/上脸）'), opt('no_face', '不露脸（只拍产品/手部/场景）'), opt('limited', '场地/道具受限'), opt('reuse', '沿用已有素材剪辑')],
      default: 'face'
    },
    {
      id: 'M8', module: 'M8', title: '时长、风格和其他要求？', type: 'single', required: true,
      why: '时长决定分秒结构；风格与其他要求会写进拍摄提示（不影响主结构）。',
      options: [opt('30', '30 秒（推荐：抖音导流短视频主流时长）'), opt('60', '60 秒（信息更多，适合预告/机制复杂）'), opt('auto', '让系统推荐'), opt('other', '有其他时长/风格要求')],
      default: '30'
    }
  ];

  /* ---------- conditional follow-ups (≤6 total, ≤2/module, depth ≤2) ---------- */
  var FOLLOWUPS = {
    M1: [
      { id: 'M1.F1', when: function (a) { return (a.M1 || []).indexOf('custom') >= 0; }, title: '自定义产品的品类与价格带？', type: 'single', why: '品类/价格带影响卖点、对比与合规话术。', options: [opt('foundation', '粉底液/持妆'), opt('cushion', '气垫'), opt('concealer', '遮瑕/遮痘'), opt('setting', '定妆/散粉')], default: 'foundation', depth: 1 },
      { id: 'M1.F2', when: function (a) { return (a.M1 || []).indexOf('update') >= 0; }, title: '这次资料更新了什么？', type: 'text', why: '新色号/新价格/新包装会影响台词中的具体信息。', placeholder: '例如：新增 3 个色号、价格从 129 调到 99', skip_default: '未提供，生成不含具体更新的通用版', depth: 1 }
    ],
    M2: [
      { id: 'M2.F1', when: function (a) { return (a.M2 || []).indexOf('specific') >= 0; }, title: '最想帮这类人解决的一个问题是什么？', type: 'text', required: true, why: '一个具体痛点能让钩子更准；这句话会直接进脚本开场。', placeholder: '例如：油皮下午就暗沉脱妆、黄黑皮选不到自然色号', skip_default: '未提供，用品类通用痛点', depth: 1 },
      { id: 'M2.F2', when: function (a) { return (a.M2 || []).indexOf('specific') >= 0; }, title: '有没有典型使用场景？', type: 'single', why: '场景让画面更有代入感（通勤/约会/拍摄）。', options: [opt('commute', '通勤/上班'), opt('date', '约会/聚会'), opt('shoot', '拍照/出镜'), opt('daily', '日常随便用')], default: 'daily', skippable: true, depth: 2 }
    ],
    M3: [
      { id: 'M3.F1', when: function (a) { return (a.M3 || []).indexOf('mine') >= 0; }, title: '你想重点讲的核心卖点？', type: 'text', required: true, why: '你指定的卖点会作为脚本主线；系统再补 2 个辅助点。', placeholder: '例如：24 小时持妆不暗沉、一秒遮瑕', skip_default: '未提供，改用系统按品类推荐的卖点', depth: 1 },
      { id: 'M3.F2', when: function (a) { return (a.M3 || []).indexOf('mine') >= 0; }, title: '观众买这类产品最常见的顾虑？', type: 'single', why: '提前化解顾虑能降低进房后的流失。', options: [opt('cake', '卡粉/假面'), opt('oxidize', '暗沉/氧化'), opt('shade', '色号不自然'), opt('longevity', '持妆不够久'), opt('none', '没有明显顾虑')], default: 'cake', skippable: true, depth: 2 }
    ],
    M4: [
      { id: 'M4.F1', when: function (a) { var v = a.M4 || []; return v.indexOf('none') < 0 && (v.indexOf('face') >= 0 || v.indexOf('ba') >= 0 || v.indexOf('ingredient') >= 0); }, title: '最能说服人的一个具体演示是？', type: 'text', why: '具体演示 = S2 证明段的画面；越具体越容易照着拍。', placeholder: '例如：半边脸上妆在自然光下对比、纸巾按压不脱妆', skip_default: '未提供，按素材类型给通用演示方案', depth: 1 }
    ],
    M5: [
      { id: 'M5.F1', when: function (a) { var v = a.M5 || []; return v.indexOf('none') < 0 && v.length > 0; }, title: '活动详情（价格/赠品/时间/限制），可只填确定的', type: 'text', why: '写清楚具体数字与时间，进房理由才具体；未确认的数字不会编造。', placeholder: '例如：直播价 89、拍一发六、仅限今晚 20:00–24:00、限量 300 单', skip_default: '未提供，生成不含具体数字的通用权益版', depth: 1 },
      { id: 'M5.F2', when: function (a) { var v = a.M5 || []; return v.indexOf('none') < 0 && v.length > 0; }, title: '这些权益里最想强调哪一项？', type: 'single', why: '只强调一项，观众才记得住。', options: [opt('price', '价格最低'), opt('gift', '赠品最多'), opt('bundle', '一次到手最全'), opt('limited', '限量/限时'), opt('none', '都一般，随便')], default: 'price', skippable: true, depth: 2 }
    ],
    M6: [
      { id: 'M6.F1', when: function (a) { return (a.M6 || []).indexOf('scheduled') >= 0; }, title: '开播时间？', type: 'text', why: '预告需要有明确时间，观众才知道什么时候回来。', placeholder: '例如：今晚 8 点', skip_default: '未提供，用「今晚开播」通用说法', depth: 1 }
    ],
    M7: [
      { id: 'M7.F1', when: function (a) { return (a.M7 || []).indexOf('no_face') >= 0; }, title: '不露脸时，有哪些可用的产品/手部/场景素材？', type: 'text', why: '不露脸也能拍：产品特写、手部试色、桌面场景都能成立。', placeholder: '例如：产品平铺、手部试色、桌面氛围、成分特写', skip_default: '未提供，给「不露脸替代拍法」清单', depth: 1 }
    ],
    M8: [
      { id: 'M8.F1', when: function (a) { return (a.M8 || []).indexOf('other') >= 0; }, title: '具体时长/风格要求？', type: 'text', why: '你的要求会写进拍摄提示；不改变主结构。', placeholder: '例如：45 秒、轻剧情、希望有字幕大字', skip_default: '未提供，按 30s + 清爽口播风格生成', depth: 1 },
      { id: 'M8.F2', when: function (a) { return (a.M8 || []).indexOf('other') >= 0; }, title: '有没有必须出现 / 绝对不能出现的内容？', type: 'text', why: '合规与品牌要求会进入检查项（不承诺效果、不使用绝对化词）。', placeholder: '例如：必须出现品牌 logo；不能说「永久」「100%」', skip_default: '未提供，按通用合规规则检查', depth: 2 }
    ]
  };
  S.FOLLOWUPS = FOLLOWUPS;
  S.BASE = BASE;

  /* ---------- schema (fallback) ---------- */
  function fallbackSchema() {
    return {
      schema_version: '2.0-fallback',
      source: 'frontend-fallback',
      title: '本次推广信息',
      intro: '大约 2–3 分钟；不确定的题可以直接跳过，系统会给默认值并在总结里标注。',
      limits: LIMITS,
      modules: MODULES.map(function (m) {
        return {
          id: m.id, title: m.title, intro: m.intro,
          questions: BASE.filter(function (q) { return q.module === m.id; }).concat(FOLLOWUPS[m.id] || [])
        };
      })
    };
  }
  S.schema = fallbackSchema();
  S.adoptSchema = function (schema) {
    if (!schema || !Array.isArray(schema.modules) || !schema.modules.length) return false;
    S.schema = schema;
    if (schema.limits) S.LIMITS = Object.assign(LIMITS, schema.limits);
    // keep fallback follow-up rules for local state machine; official schema questions are used for display only
    S.externalSchema = true;
    return true;
  };
  S.loadOfficialSchema = function () {
    // 1) window global (if product-survey ships a script) 2) json fetch (same origin)
    if (window.SURVEY_SCHEMA) { S.adoptSchema(window.SURVEY_SCHEMA); return Promise.resolve(true); }
    return fetch('js/content/survey/survey_schema.json', { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { if (j) { S.adoptSchema(j.data || j); return true; } return false; })
      .catch(function () { return false; });
  };

  /* ---------- state machine ---------- */
  S.newState = function (opts) {
    return {
      schema_version: S.schema.schema_version || '2.0',
      answers: {}, followups: {}, skipped: {}, defaults_applied: {},
      cursor: 0, branch_trace: [],
      started_at: new Date().toISOString(),
      demo: (opts && opts.demo) || ''
    };
  };
  function allQuestionsMap() {
    var map = {};
    BASE.concat.apply(BASE, Object.keys(FOLLOWUPS).map(function (k) { return FOLLOWUPS[k]; })).forEach(function (q) { map[q.id] = q; });
    return map;
  }
  S.questionById = function (id) { return allQuestionsMap()[id]; };

  /** deterministic screen list given answers: base 8 + triggered follow-ups (≤6, depth≤2) */
  S.steps = function (state) {
    var steps = [];
    var followCount = 0;
    MODULES.forEach(function (m) {
      var base = BASE.filter(function (q) { return q.module === m.id; })[0];
      if (!base) return;
      steps.push(base);
      var hasBase = state.answers[base.id] != null;
      if (!hasBase) return;
      if (followCount >= S.LIMITS.max_followups) return;
      var fus = (FOLLOWUPS[m.id] || []).filter(function (f) {
        if (f.depth > (S.LIMITS.max_depth || 2)) return false;
        try { return f.when(state.answers); } catch (e) { return false; }
      }).slice(0, S.LIMITS.max_followups_per_module);
      fus.forEach(function (f) {
        if (followCount >= S.LIMITS.max_followups) return;
        followCount++;
        steps.push(f);
      });
      // depth-2 follow-ups only when depth-1 answered
      var depth2 = (FOLLOWUPS[m.id] || []).filter(function (f) { return f.depth === 2; });
      if (depth2.length) {
        var d1 = (FOLLOWUPS[m.id] || []).filter(function (f) { return f.depth === 1; })[0];
        if (d1 && state.answers[d1.id] != null && !steps.some(function (x) { return x.id === depth2[0].id; }) && followCount < S.LIMITS.max_followups) {
          followCount++;
          steps.push(depth2[0]);
        }
      }
    });
    return steps.slice(0, S.LIMITS.max_screens);
  };
  S.answered = function (state, id) { return state.answers[id] != null; };
  S.currentStep = function (state) {
    var steps = S.steps(state);
    var idx = Math.max(0, Math.min(state.cursor || 0, steps.length - 1));
    // advance to first unanswered
    if (state.answers[steps[idx].id] != null) {
      for (var i = 0; i < steps.length; i++) { if (state.answers[steps[i].id] == null) { idx = i; break; } }
    }
    return { step: steps[idx], index: idx, steps: steps, total: steps.length };
  };
  S.answer = function (state, id, value) {
    state.answers[id] = value;
    delete state.skipped[id];
    var steps = S.steps(state);
    var idx = steps.map(function (s) { return s.id; }).indexOf(id);
    // find next unanswered after id
    var next = idx + 1;
    for (; next < steps.length; next++) { if (state.answers[steps[next].id] == null) break; }
    state.cursor = Math.min(next, steps.length - 1);
    state.updated_at = new Date().toISOString();
    return state;
  };
  S.skip = function (state, id) {
    var q = S.questionById(id) || {};
    state.skipped[id] = true;
    state.answers[id] = q.default != null ? q.default : (q.skip_default || '（未填写，使用默认）');
    state.defaults_applied[id] = q.skip_default || (q.default != null ? String(q.default) : '默认值');
    var steps = S.steps(state);
    var idx = steps.map(function (s) { return s.id; }).indexOf(id);
    state.cursor = Math.min(idx + 1, steps.length - 1);
    return state;
  };
  S.back = function (state) {
    var cur = S.currentStep(state);
    state.cursor = Math.max(0, cur.index - 1);
    return state;
  };
  S.goto = function (state, id) {
    var steps = S.steps(state);
    var idx = steps.map(function (s) { return s.id; }).indexOf(id);
    if (idx >= 0) state.cursor = idx;
    return state;
  };
  S.progress = function (state) {
    var steps = S.steps(state);
    var answered = steps.filter(function (s) { return state.answers[s.id] != null; }).length;
    var follow = steps.filter(function (s) { return s.id.indexOf('.') > 0; }).length;
    return { screen_count: steps.length, answered: answered, followup_count: follow, percent: Math.round(answered / steps.length * 100) };
  };
  S.isComplete = function (state) {
    var steps = S.steps(state);
    return steps.every(function (s) { return state.answers[s.id] != null; });
  };

  /* ---------- labels & brief ---------- */
  S.optionLabel = function (q, v) {
    if (Array.isArray(q.options)) {
      var o = q.options.filter(function (x) { return x.value === v; })[0];
      return o ? o.label : String(v);
    }
    return String(v);
  };
  S.answerLabels = function (q, v) {
    if (v == null) return '';
    if (Array.isArray(v)) return v.map(function (x) { return S.optionLabel(q, x); }).join('、');
    if (q && q.type === 'single' && Array.isArray(q.options)) return S.optionLabel(q, v);
    return String(v);
  };
  S.buildBrief = function (state) {
    var steps = S.steps(state);
    var modules = {};
    MODULES.forEach(function (m) {
      modules[m.id] = { title: m.title, answers: {}, defaults: {}, skipped: {} };
    });
    steps.forEach(function (q) {
      var mod = q.module || (q.id.split('.')[0]);
      if (!modules[mod]) modules[mod] = { title: mod, answers: {}, defaults: {}, skipped: {} };
      modules[mod].answers[q.id] = { question: q.title, value: state.answers[q.id], label: S.answerLabels(q, state.answers[q.id]), skipped: !!state.skipped[q.id], default_applied: state.defaults_applied[q.id] || '' };
    });
    var brand = LF.mode && LF.mode.getBrand ? LF.mode.getBrand() : { brand: '', category: '底妆' };
    var brief = {
      schema_version: '2.0',
      source: 'frontend-fallback',
      completed: true,
      completed_at: new Date().toISOString(),
      brand: brand.brand || '',
      category: brand.category || '底妆',
      modules: modules,
      defaults_applied: Object.keys(state.defaults_applied).map(function (k) { return { question: k, value: state.defaults_applied[k] }; }),
      skipped: Object.keys(state.skipped),
      branch_trace: S.steps(state).map(function (s, i) {
        return { order: i + 1, id: s.id, module: s.module, followup: s.id.indexOf('.') > 0, reason: s.why || '' };
      }),
      limits: { max_screens: S.LIMITS.max_screens, max_followups: S.LIMITS.max_followups, screens: steps.length, followups: steps.filter(function (s) { return s.id.indexOf('.') > 0; }).length }
    };
    return brief;
  };
  S.summary = function (state) {
    var steps = S.steps(state);
    return MODULES.map(function (m) {
      var qs = steps.filter(function (q) { return (q.module || q.id.split('.')[0]) === m.id; });
      return {
        id: m.id, title: m.title,
        rows: qs.map(function (q) {
          return {
            id: q.id, question: q.title, followup: q.id.indexOf('.') > 0,
            value: state.answers[q.id], label: S.answerLabels(q, state.answers[q.id]),
            skipped: !!state.skipped[q.id], isDefault: !!state.defaults_applied[q.id]
          };
        })
      };
    });
  };

  /* ---------- demo states for screenshots ---------- */
  S.demoState = function (kind) {
    var st = S.newState();
    if (kind === 'welcome') return st;
    var pre = {
      M1: 'library', M2: 'specific', M3: 'mine', M4: ['face', 'ba'], M5: ['price', 'gift'], M6: 'scheduled', M7: 'face', M8: '30'
    };
    Object.keys(pre).forEach(function (k) { st.answers[k] = pre[k]; });
    st.answers['M2.F1'] = '油皮下午就暗沉脱妆';
    st.answers['M3.F1'] = '24 小时持妆不暗沉、一秒遮瑕';
    if (kind === 'summary' || kind === 'followup') {
      FOOTER_FILL(st);
    }
    return st;
  };
  function FOOTER_FILL(st) {
    ['M1', 'M2', 'M3', 'M5', 'M6', 'M7', 'M8', 'M4'].forEach(function (m) {
      var fus = (FOLLOWUPS[m] || []);
      fus.forEach(function (f) {
        if (st.answers[f.id] == null && f.depth === 1) {
          st.answers[f.id] = f.type === 'text' ? (f.placeholder ? f.placeholder.replace('例如：', '') : '已按系统建议填写') : (f.default || 'default');
        }
      });
    });
  }
  S.demoState = function (kind) {
    var st = S.newState();
    if (kind === 'welcome' || kind === 'empty') return st;
    if (kind === 'q') {
      // 只答了 M1，当前停在 M2 基础题（用于"量表问题"截图）
      st.answers.M1 = 'library';
      st.cursor = 1;
      return st;
    }
    var pre = { M1: 'library', M2: 'specific', M3: 'mine', M4: ['face', 'ba'], M5: ['price', 'gift'], M6: 'scheduled', M7: 'face', M8: '30' };
    Object.keys(pre).forEach(function (k) { st.answers[k] = pre[k]; });
    st.answers['M2.F1'] = '油皮下午就暗沉脱妆';
    st.answers['M3.F1'] = '24 小时持妆不暗沉、一秒遮瑕';
    if (kind === 'summary' || kind === 'complete') {
      ['M1', 'M2', 'M3', 'M4', 'M5', 'M6', 'M7', 'M8'].forEach(function (m) {
        (FOLLOWUPS[m] || []).forEach(function (f) {
          if (f.depth === 1 && st.answers[f.id] == null) {
            if (f.id === 'M5.F1') st.answers[f.id] = '直播价 89、拍一发六、今晚 20:00–24:00、限量 300 单';
            else if (f.id === 'M6.F1') st.answers[f.id] = '今晚 8 点';
            else st.answers[f.id] = f.type === 'text' ? '已按系统建议填写' : (f.default || 'price');
          }
        });
      });
    }
    return st;
  };

  /* ---------- API bridge (optional) ---------- */
  S.apiNext = function (state) {
    return LF.api.post('/api/survey/next', { answers: state.answers, followups: state.followups, current: (S.currentStep(state).step || {}).id })
      .then(function (res) {
        var d = (res && res.data) ? res.data : res;
        if (d && d.next) S.externalNext = d;
        return d;
      });
  };
  S.apiSchema = function () {
    return LF.api.get('/api/survey/schema').then(function (res) {
      var d = (res && res.data) ? res.data : res;
      if (d && d.schema) { S.adoptSchema(d.schema); return d; }
      return null;
    });
  };

  /* ---------- draft persistence ---------- */
  S.save = function (state) { try { localStorage.setItem('lf.survey.draft.v1', JSON.stringify(state)); return true; } catch (e) { return false; } };
  S.load = function () { try { var s = localStorage.getItem('lf.survey.draft.v1'); return s ? JSON.parse(s) : null; } catch (e) { return null; } };
  S.clear = function () { try { localStorage.removeItem('lf.survey.draft.v1'); } catch (e) { /* noop */ } };
})();
