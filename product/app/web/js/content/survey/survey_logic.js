/*!
 * survey_logic.js — 自适应量表前端逻辑助手（零依赖，浏览器 + CommonJS 双用）
 * 与 work/product_survey/survey_engine.py 同构：条件求值 / 个性化 / 校验 / 出题调度 / 总结页 / brief 兜底。
 * 在线时以 POST /api/survey/next 为准；本模块用于：选项个性化、离线 fallback、校验、调试。
 * 用法：
 *   <script src="js/content/survey/survey_logic.js"></script>
 *   const schema = await LF_SURVEY.loadSchema('js/content/survey/survey_schema.json');
 *   const q = LF_SURVEY.personalize(schema, 'm2_persona', answers, {library});
 *   const ok = LF_SURVEY.validateAnswer(schema, 'm4_materials', ['none']);
 * 版本 1.0.0（对应 survey_schema.json v1.0.0）。
 */
(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else (root.LF_SURVEY = root.LF_SURVEY || api);
})(typeof window !== 'undefined' ? window : this, function () {
  'use strict';
  var OPS = {
    eq: function (a, b) { return a === b; },
    neq: function (a, b) { return a !== b; },
    'in': function (a, b) { return (Array.isArray(b) ? b : [b]).indexOf(a) >= 0; },
    not_in: function (a, b) { return (Array.isArray(b) ? b : [b]).indexOf(a) < 0; },
    exists: function (a) { return a !== null && a !== undefined && a !== '' && !(Array.isArray(a) && a.length === 0); },
    truthy: function (a) { return !!a; },
    contains: function (a, b) { return Array.isArray(a) ? a.indexOf(b) >= 0 : a === b; },
    contains_any: function (a, b) {
      var list = Array.isArray(b) ? b : [b];
      return Array.isArray(a) ? list.some(function (x) { return a.indexOf(x) >= 0; }) : list.indexOf(a) >= 0;
    },
    not_contains: function (a, b) { return Array.isArray(a) ? a.indexOf(b) < 0 : a !== b; },
    not_contains_any: function (a, b) {
      var list = Array.isArray(b) ? b : [b];
      return Array.isArray(a) ? !list.some(function (x) { return a.indexOf(x) >= 0; }) : list.indexOf(a) < 0;
    }
  };
  var DEFAULTS = { 'product.category': 'base_makeup', 'product.price_band': 'unknown' };
  var STYLE_LABEL = { review: '真实测评风', lecture: '干货讲解风', friend: '闺蜜种草风', compare: '对比测评风', story: '场景剧情风', auto: '系统推荐' };

  function evaluate(cond, answers, facts) {
    if (cond === null || cond === undefined) return true;
    if (cond.all) return cond.all.every(function (c) { return evaluate(c, answers, facts); });
    if (cond.any) return cond.any.some(function (c) { return evaluate(c, answers, facts); });
    if (cond.not) return !evaluate(cond.not, answers, facts);
    var fn = OPS[cond.op];
    if (!fn) return false; // 无法求值按不触发（永不无限追问）
    var raw;
    if (cond.question) raw = (answers || {})[cond.question];
    else if (cond.fact) raw = (facts || {})[cond.fact] !== undefined ? facts[cond.fact] : DEFAULTS[cond.fact];
    else return false;
    return fn(raw, cond.value);
  }

  function describe(cond) {
    if (!cond) return '';
    if (cond.all) return cond.all.map(describe).join(' 且 ');
    if (cond.any) return cond.any.map(describe).join(' 或 ');
    if (cond.not) return '非(' + describe(cond.not) + ')';
    var target = cond.question || ('事实:' + cond.fact);
    if (cond.op === 'exists') return target + ' 已填写';
    if (cond.op === 'truthy') return target + ' 有内容';
    return target + ' ' + cond.op + ' ' + JSON.stringify(cond.value);
  }

  function profileOf(schema, category) {
    return (schema.category_profiles || {})[category || 'base_makeup'] || schema.category_profiles.base_makeup;
  }

  function resolveFacts(schema, answers, library) {
    answers = answers || {};
    library = library || {};
    var meta = answers.m1_pick_product && answers.m1_pick_product !== '__system_recommend__'
      ? (library[answers.m1_pick_product] || {}) : {};
    var category = (answers.m1_custom_category && answers.m1_custom_category !== 'unsure')
      ? answers.m1_custom_category : (meta.category || 'base_makeup');
    if (!schema.category_profiles[category]) category = 'base_makeup';
    var prof = profileOf(schema, category);
    var duration, style;
    var arg = answers.m8_duration_style || 'auto';
    var preset = { s30_review: [30, 'review'], s60_review: [60, 'review'], s30_friend: [30, 'friend'], s60_lecture: [60, 'lecture'] };
    if (preset[arg]) { duration = preset[arg][0]; style = preset[arg][1]; }
    else if (arg === 'custom') {
      duration = { s15: 15, s30: 30, s45: 45, s60: 60, s90: 90 }[answers.m8_custom_duration] || prof.duration_seconds;
      style = (answers.m8_custom_style && answers.m8_custom_style !== 'unsure') ? answers.m8_custom_style : prof.style;
    } else { duration = prof.duration_seconds; style = prof.style; }
    return {
      'product.source': answers.m1_product || 'unsure',
      'product.id': answers.m1_pick_product || meta.id || null,
      'product.category': category,
      'product.category_label': prof.label,
      'product.price_band': answers.m1_custom_price || meta.price_band || 'unknown',
      'product.spec': answers.m1_spec || meta.spec || null,
      'product.update_note': answers.m1_update_note || [],
      'audience.type': answers.m2_audience || 'unsure',
      'audience.persona': answers.m2_persona || null,
      'audience.problem': answers.m2_problem || null,
      'selling.mode': answers.m3_selling || 'unsure',
      'selling.points': sellingPoints(answers, prof),
      'selling.concern': answers.m3_concern || ['none'],
      'materials.available': (answers.m4_materials || ['none']).filter(function (x) { return x !== 'none'; }),
      'materials.demo_actions': answers.m4_demo || prof.demo_recommend,
      'offer.types': (answers.m5_offer || ['none']).filter(function (x) { return x !== 'none'; }),
      'offer.confirm_state': answers.m5_confirm || 'not_applicable',
      'offer.details': answers.m5_details || '',
      'live.status': answers.m6_live_status || 'unknown',
      'live.start_time': answers.m6_start_time || null,
      'shooting.constraints': (answers.m7_shooting || ['no_limit']).filter(function (x) { return x !== 'face_yes' && x !== 'no_limit'; }),
      'shooting.presentation': answers.m7_noface_presentation || 'auto',
      'prefs.duration_style': arg,
      'prefs.duration': duration,
      'prefs.style': style
    };
  }

  function sellingPoints(answers, prof) {
    var mode = answers.m3_selling;
    if (mode === 'pick') {
      var picked = (answers.m3_pick || []).filter(function (p) { return p !== '__system_recommend__'; });
      return picked.length ? picked : prof.sell_recommend;
    }
    if (mode === 'emphasis') return answers.m3_emphasis ? [answers.m3_emphasis] : prof.sell_recommend;
    return prof.sell_recommend;
  }

  function optionMap(question) {
    var map = {};
    (question.options || []).forEach(function (o) { map[o.value] = o; });
    return map;
  }

  function labelOf(schema, qid, value) {
    var q = (schema.questions || []).filter(function (x) { return x.id === qid; })[0];
    if (!q) return String(value);
    var map = optionMap(q);
    return map[value] ? map[value].label : String(value);
  }

  function personalize(schema, qid, answers, facts, library) {
    answers = answers || {};
    facts = facts || resolveFacts(schema, answers, library);
    var q = (schema.questions || []).filter(function (x) { return x.id === qid; })[0];
    if (!q) return null;
    var out = JSON.parse(JSON.stringify({
      id: q.id, module: q.module, level: q.level, type: q.type, title: q.title,
      help: q.help, why: q.why, required: !!q.required, default: q.default,
      skip_behavior: q.skip_behavior, placeholder: q.placeholder, examples: q.examples || [],
      max_length: q.max_length, max_select: q.max_select, allow_other: !!q.allow_other,
      quick_chips: q.quick_chips || [], context_note: q.context_note || null,
      depth: q.depth || 0, parent: q.parent || null, options: []
    }));
    (q.title_variants || []).some(function (v) { if (evaluate(v.when, answers, facts)) { out.title = v.title; return true; } return false; });
    (q.help_variants || []).some(function (v) {
      if (evaluate(v.when, answers, facts)) {
        if (v.help) out.help = v.help;
        if (v.placeholder) out.placeholder = v.placeholder;
        return true;
      }
      return false;
    });
    var cat = facts['product.category'];
    if (q.quick_chips_by_category && q.quick_chips_by_category[cat]) out.quick_chips = q.quick_chips_by_category[cat];
    if (q.options_dynamic) out.options_dynamic = q.options_dynamic;
    var prof = profileOf(schema, cat);
    var profileField = { m2_persona: 'persona_recommend', m3_pick: 'sell_recommend', m4_demo: 'demo_recommend' }[qid];
    var rec = [], other = [];
    (q.options || []).forEach(function (o) {
      if (o.show_when && !evaluate(o.show_when, answers, facts)) return;
      var opt = {
        value: o.value, label: o.label, description: o.description || '',
        exclusive: !!o.exclusive, exclusive_group: o.exclusive_group || null,
        recommended: false, recommend_reason: null
      };
      if (o.recommended) { opt.recommended = true; opt.recommend_reason = '优先推荐'; }
      if (o.recommended_when && evaluate(o.recommended_when, answers, facts)) { opt.recommended = true; opt.recommend_reason = '适合你现在的情况'; }
      if (o.profile_recommend && profileField && prof[profileField].indexOf(o.value) >= 0) { opt.recommended = true; opt.recommend_reason = '按产品类型推荐'; }
      (opt.recommended ? rec : other).push(opt);
    });
    out.options = rec.concat(other);
    out.recommended_values = rec.map(function (o) { return o.value; });
    return out;
  }

  function validateAnswer(schema, qid, value) {
    var q = (schema.questions || []).filter(function (x) { return x.id === qid; })[0];
    if (!q) return { ok: false, errors: ['未知题目'] };
    var errors = [];
    if (q.type === 'single') {
      if (typeof value !== 'string' || !value) errors.push('单选需要一个选项值');
      else {
        var vals = (q.options || []).map(function (o) { return o.value; });
        if (vals.indexOf(value) < 0 && !q.options_dynamic && !q.allow_other) errors.push('选项不存在');
      }
    } else if (q.type === 'multi') {
      if (!Array.isArray(value) || !value.length) errors.push('多选至少选一项');
      else {
        var map = optionMap(q), seen = {}, groups = {};
        value.forEach(function (v) {
          if (seen[v]) errors.push('选项重复');
          seen[v] = 1;
          if (!map[v] && !q.allow_other) errors.push('选项不存在: ' + v);
          if (map[v] && map[v].exclusive && value.length > 1) errors.push('互斥选项不能与其他选项同选');
          if (map[v] && map[v].exclusive_group) {
            groups[map[v].exclusive_group] = groups[map[v].exclusive_group] || [];
            groups[map[v].exclusive_group].push(v);
          }
        });
        if (q.max_select && value.length > q.max_select) errors.push('最多选 ' + q.max_select + ' 项');
        Object.keys(groups).forEach(function (g) { if (groups[g].length > 1) errors.push('互斥组只能选一项'); });
      }
    } else if (q.type === 'text') {
      if (typeof value !== 'string') errors.push('文本答案需要字符串');
      else if (q.max_length && value.length > q.max_length) errors.push('超过最长 ' + q.max_length + ' 字');
    }
    if (q.required && (value === '' || value === null || value === undefined || (Array.isArray(value) && !value.length))) errors.push('此题必答');
    return { ok: errors.length === 0, errors: errors };
  }

  // ---- 离线 fallback 出题调度（与 Python 引擎同构；在线时用后端结果）----
  function createSession(schema, options) {
    options = options || {};
    var followupIndex = {};
    (schema.follow_ups || []).forEach(function (f) { followupIndex[f.id] = f; });
    var questions = {};
    (schema.questions || []).forEach(function (q) { questions[q.id] = q; });
    var modules = {};
    (schema.modules || []).forEach(function (m) { modules[m.id] = m; });
    var baseOrder = (schema.modules || []).map(function (m) { return m.base_question_id; });
    var limits = schema.limits;
    var threshold = 80;
    var st = {
      answers: {}, asked: [], skipped: [], defaulted: [], defaults: {},
      blocked: {}, followupCount: 0, moduleCounts: {}, baseIndex: 0,
      current: null, mode: 'welcome', deferredAsked: [], trace: {}, history: []
    };
    function modeOf(qid) {
      var f = followupIndex[qid];
      if (!f) return 'base';
      return (f.defer || f.priority < threshold) ? 'deferred' : 'immediate';
    }
    function parentDone(q) { return !q.parent || st.answers[q.parent] !== undefined; }
    function triggered(qid) {
      if (st.asked.indexOf(qid) >= 0 || st.blocked[qid] || st.skipped.indexOf(qid) >= 0) return false;
      var q = questions[qid];
      if (!q || q.level !== 'followup') return false;
      return evaluate(q.depends_on, st.answers) && parentDone(q);
    }
    function ready(mode) {
      return Object.keys(followupIndex).filter(function (fid) {
        return triggered(fid) && modeOf(fid) === mode;
      }).sort(function (a, b) {
        var fa = followupIndex[a], fb = followupIndex[b];
        return fb.priority - fa.priority || modules[fa.module].order - modules[fb.module].order || fa.depth - fb.depth;
      });
    }
    function canAsk(qid) {
      var q = questions[qid];
      var reserve = q.reserve_child_slot ? 1 : 0;
      return st.followupCount + 1 + reserve <= limits.max_follow_ups
        && (st.moduleCounts[q.module] || 0) < limits.max_follow_ups_per_module
        && (q.depth || 1) <= limits.max_depth;
    }
    function block(qid, reason) {
      if (st.blocked[qid]) return;
      st.blocked[qid] = reason;
      st.defaulted.push(qid);
      st.defaults[qid] = questions[qid].default;
      st.trace[qid] = { shown: false, reason: reason };
      Object.keys(followupIndex).forEach(function (fid) {
        if (followupIndex[fid].parent === qid && st.asked.indexOf(fid) < 0) block(fid, 'parent_skipped');
      });
    }
    function drain(mode) {
      while (true) {
        var list = ready(mode);
        if (!list.length) return null;
        var qid = list[0];
        if (canAsk(qid)) return qid;
        block(qid, 'budget_cap');
      }
    }
    function advance() {
      var next = drain('immediate');
      if (next) { st.current = next; st.asked.push(next); st.mode = 'question'; return; }
      if (st.baseIndex < baseOrder.length) { st.current = baseOrder[st.baseIndex]; st.asked.push(st.current); st.mode = 'question'; return; }
      next = drain('deferred');
      if (next) { st.current = next; st.asked.push(next); st.deferredAsked.push(next); st.mode = 'question'; return; }
      st.current = null; st.mode = 'summary';
    }
    function view() {
      if (st.mode === 'summary') return { screen: 'summary', state: snapshot() };
      if (st.mode === 'welcome') return { screen: 'welcome', welcome: schema.welcome, limits: limits };
      var q = personalize(schema, st.current, st.answers);
      return {
        screen: 'question', question: q, can_skip: st.current.indexOf('m') === 0 && questions[st.current].level === 'followup' && questions[st.current].skip_behavior.allowed,
        branch_reason: describe(questions[st.current].depends_on),
        progress: {
          screen_index: st.asked.length,
          total: Math.min(limits.max_screens, limits.max_base_questions + st.followupCount + ready('immediate').length + ready('deferred').length),
          followup_count: st.followupCount, followups_cap: limits.max_follow_ups,
          max_screens: limits.max_screens
        }
      };
    }
    var session = {
      state: st,
      start: function () { st.mode = 'welcome'; return view(); },
      next: function () { if (st.mode === 'welcome') { st.mode = 'question'; advance(); } return view(); },
      answer: function (qid, value) {
        if (st.mode !== 'question' || qid !== st.current) return { ok: false, errors: ['当前不是这道题'] };
        var v = validateAnswer(schema, qid, value);
        if (!v.ok) return { ok: false, errors: v.errors, view: view() };
        var q = questions[qid];
        st.answers[qid] = value;
        if (q.level === 'base') st.baseIndex += 1;
        else { st.followupCount += 1; st.moduleCounts[q.module] = (st.moduleCounts[q.module] || 0) + 1; }
        st.trace[qid] = { shown: true, reason: 'asked', mode: modeOf(qid) };
        st.history.push({ qid: qid, value: value });
        st.current = null; advance();
        return { ok: true, view: view() };
      },
      skip: function (qid) {
        if (st.mode !== 'question' || qid !== st.current) return { ok: false, errors: ['当前不是这道题'] };
        var q = questions[qid];
        if (q.level === 'base' || !q.skip_behavior.allowed) return { ok: false, errors: ['这题不能跳过'] };
        st.skipped.push(qid); st.defaulted.push(qid);
        st.followupCount += 1; st.moduleCounts[q.module] = (st.moduleCounts[q.module] || 0) + 1;
        st.defaults[qid] = q.default;
        st.trace[qid] = { shown: true, reason: 'skipped', mode: modeOf(qid) };
        st.history.push({ qid: qid, value: null });
        st.current = null; advance();
        return { ok: true, view: view() };
      },
      back: function () {
        if (!st.history.length) return { ok: false };
        st.current = st.history[st.history.length - 1].qid; st.mode = 'question';
        return { ok: true, view: view() };
      },
      snapshot: snapshot
    };
    function snapshot() {
      return {
        answers: st.answers, asked: st.asked.slice(), skipped: st.skipped.slice(),
        defaulted: st.defaulted.slice(), defaults: st.defaults,
        followup_count: st.followupCount, screens: st.asked.length,
        capped: Object.keys(st.blocked).sort(), deferred_asked: st.deferredAsked.slice(),
        trace: st.trace
      };
    }
    return session;
  }

  async function loadSchema(url) {
    var res = await fetch(url, { cache: 'no-store' });
    if (!res.ok) throw new Error('schema 加载失败: ' + res.status);
    return res.json();
  }

  return {
    version: '1.0.0',
    schemaPath: 'js/content/survey/survey_schema.json',
    briefSchemaPath: 'js/content/survey/brief_schema.json',
    evaluate: evaluate,
    describe: describe,
    resolveFacts: resolveFacts,
    personalize: personalize,
    labelOf: labelOf,
    validateAnswer: validateAnswer,
    createSession: createSession,
    loadSchema: loadSchema,
    STYLE_LABEL: STYLE_LABEL
  };
});
