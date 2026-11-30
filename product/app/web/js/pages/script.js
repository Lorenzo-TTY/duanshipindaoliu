/* LIVEFLOW Quant Studio · Round4 脚本工作台（客户版浅色） */
(function () {
  'use strict';
  var LF = window.LF;
  var U = LF.util;
  var st = { script: null, activeVariant: 'main', saving: false, regenerating: false };

  function getBrief() {
    try { if (LF.mode && LF.mode.getBrief) return LF.mode.getBrief(); } catch (e) { /* noop */ }
    try { return JSON.parse(localStorage.getItem('lf.brief.v1') || 'null'); } catch (e) { return null; }
  }
  function getSavedScript() {
    try { if (LF.mode && LF.mode.getScript) { var s = LF.mode.getScript(); if (s) return s; } } catch (e) { /* noop */ }
    try { return JSON.parse(localStorage.getItem('lf.script.current.v1') || 'null'); } catch (e) { return null; }
  }
  function saveScript(s) {
    st.script = s;
    try { if (LF.mode && LF.mode.saveScript) LF.mode.saveScript(s); } catch (e) { /* noop */ }
    try { localStorage.setItem('lf.script.current.v1', JSON.stringify(s)); } catch (e) { /* noop */ }
    LF.state.currentScript = s;
  }
  function demoBrief() {
    var brief = {
      schema_version: '2.0', completed: true, brand: '卡姿兰', category: '底妆',
      modules: {},
      defaults_applied: [{ question: 'M5.F2', value: 'price' }],
      skipped: []
    };
    var answers = {
      M1: { value: 'library', label: '从产品库选（粉底液）' },
      M2: { value: 'specific', label: '特定人群' }, 'M2.F1': { value: '油皮下午就暗沉脱妆', label: '油皮下午就暗沉脱妆' }, 'M2.F2': { value: 'commute', label: '通勤/上班' },
      M3: { value: 'mine', label: '我有想重点讲的卖点' }, 'M3.F1': { value: '24 小时持妆不暗沉、一秒遮瑕', label: '24 小时持妆不暗沉、一秒遮瑕' }, 'M3.F2': { value: 'cake', label: '卡粉/假面' },
      M4: { value: ['product', 'face', 'ba'], label: '产品实拍、真人上脸演示、前后对比' },
      M5: { value: ['price', 'gift'], label: '直播价/专属价、赠品/加赠' }, 'M5.F1': { value: '直播价 89、拍一发六、今晚 20:00–24:00、限量 300 单', label: '直播价 89、拍一发六、今晚 20:00–24:00' }, 'M5.F2': { value: 'price', label: '价格最低' },
      M6: { value: 'scheduled', label: '预告（稍后开播）' }, 'M6.F1': { value: '今晚 8 点', label: '今晚 8 点' },
      M7: { value: 'face', label: '真人出镜' },
      M8: { value: '30', label: '30 秒' }
    };
    ['M1', 'M2', 'M3', 'M4', 'M5', 'M6', 'M7', 'M8'].forEach(function (m) { brief.modules[m] = { title: m, answers: {} }; });
    Object.keys(answers).forEach(function (q) { var m = q.split('.')[0]; brief.modules[m].answers[q] = Object.assign({ question: q, skipped: false, default_applied: '' }, answers[q]); });
    return brief;
  }
  function ensureScript() {
    if (st.script) return st.script;
    var brief = getBrief();
    if (!brief || !brief.modules) brief = demoBrief();
    var saved = getSavedScript();
    if (saved && saved.meta && saved.timeline && saved.__brief_matches !== false) { st.script = saved; return saved; }
    var s = LF.script.generate(brief, { duration: 30 });
    s.__brief = brief;
    saveScript(s);
    return s;
  }

  function evalOf(script) {
    var pr = script.predicted;
    if (pr && (pr.advice || pr.factors)) {
      var fobj = pr.factors || {};
      var fmap = [['hook', '钩子力'], ['pain', '痛点共鸣'], ['proof', '证明力'], ['mechanism', '机制清晰'], ['cta', 'CTA 明确']];
      var factors = fmap.map(function (x) {
        var v = fobj[x[0]];
        if (v && typeof v === 'object') v = v.score != null ? v.score : v;
        return { id: x[0], name: x[1], score: Number(v) || 0 };
      });
      return {
        predicted_v1: pr.predicted_v1 || {},
        factors: factors,
        strengths: (pr.strengths || []).map(function (s) { return typeof s === 'string' ? { why: s } : s; }),
        gaps: (pr.gaps || []).map(function (s) { return typeof s === 'string' ? { why: s } : s; }),
        advice: { items: Array.isArray(pr.advice) ? pr.advice : ((pr.advice && pr.advice.items) || []) },
        consistency_note: pr.consistency_note || '',
        disclaimer: pr.disclaimer || ''
      };
    }
    if (script.evaluation) return script.evaluation;
    var brief = script.__brief || getBrief() || demoBrief();
    return LF.script.evaluate(brief, script);
  }

  /* ---------------- HTML ---------------- */
  function metaChips(meta) {
    return '<span class="badge badge-cyan">' + U.esc(meta.duration_label || (meta.duration_s + ' 秒')) + '</span>' +
      '<span class="badge">' + U.esc((meta.content_form && meta.content_form.id) + ' ' + (meta.content_form && meta.content_form.label)) + '</span>' +
      '<span class="badge">' + U.esc((meta.intent && meta.intent.label) || '') + '</span>' +
      '<span class="badge badge-green">制作 ' + U.esc(meta.production_time && meta.production_time.label || '约 1 小时') + '</span>' +
      (meta.activity_status === 'unconfirmed' ? '<span class="badge badge-orange">活动数字待确认</span>' : '');
  }
  function asArr(v) {
    if (v == null) return [];
    if (Array.isArray(v)) return v;
    if (typeof v === 'string') return v ? [v] : [];
    if (typeof v === 'object') return Object.keys(v).map(function (k) { return (typeof v[k] === 'string' ? v[k] : k); });
    return [v];
  }
  function timelineHTML(script) {
    var tl = script.timeline || [];
    return tl.map(function (t, i) {
      var v = t.visual || {};
      var steps = asArr(v.steps).filter(function (x) { return x && typeof x === 'object'; });
      var tips = asArr(t.shooting_tips);
      var overlay = asArr(t.overlay);
      return '<article class="sc-stage" data-id="' + U.esc(t.id) + '">' +
        '<div class="sc-stage-head"><div class="sc-stage-badge">' + U.esc(t.id) + '</div>' +
        '<div class="sc-stage-title"><b>' + U.esc(t.name) + '</b><span>' + U.esc(t.start_label || (t.start + 's')) + '–' + U.esc(t.end + 's') + ' · ' + U.esc(t.purpose || '') + '</span></div>' +
        '<span class="badge badge-sm">' + U.esc((t.duration_s || (t.end - t.start)) + 's') + '</span></div>' +
        '<div class="sc-stage-body">' +
        '<div class="sc-col visual"><div class="sc-col-title">' + LF.icon('play', 12) + '画面</div>' +
        '<div class="sc-visual-main">' + U.esc(v.action || '') + '</div>' +
        '<div class="sc-visual-meta">' + U.esc(v.shot_size || '') + ' · ' + U.esc(v.camera || '') + '</div>' +
        (steps.length ? '<ul class="sc-steps">' + steps.map(function (s) { return '<li>' + U.esc(s.desc || '') + ' <span class="faint">' + (s.duration_s || s.time || '') + (s.duration_s ? 's' : '') + '</span></li>'; }).join('') + '</ul>' : (v.action ? '' : '<div class="sc-visual-meta">' + U.esc(typeof v === 'string' ? v : '') + '</div>')) +
        (v.frame_hint ? '<div class="sc-hint">' + LF.icon('spark', 11) + ' ' + U.esc(v.frame_hint) + '</div>' : '') +
        '</div>' +
        '<div class="sc-col line"><div class="sc-col-title">' + LF.icon('edit', 12) + '台词（可直接念 / 可微调）</div>' +
        '<div class="sc-voice" data-edit="' + i + '" contenteditable="true" spellcheck="false">' + U.esc(t.voiceover || '') + '</div>' +
        '<div class="sc-sub-row"><span class="sc-sub-label">字幕重点</span><span class="sc-sub">' + U.esc(t.subtitle || '') + '</span></div>' +
        '</div>' +
        '<div class="sc-col tips"><div class="sc-col-title">' + LF.icon('info', 12) + '拍摄提示</div>' +
        '<ul class="sc-tips">' + tips.map(function (x) { return '<li>' + U.esc(x) + '</li>'; }).join('') + '</ul>' +
        (overlay.length ? '<div class="sc-overlay">贴片：' + overlay.map(function (x) { return '<span>' + U.esc(x) + '</span>'; }).join('') + '</div>' : '') +
        '<div class="sc-transition">转场：' + U.esc(t.transition || '硬切') + '</div>' +
        '</div></div></article>';
    }).join('');
  }
  function evalHTML(script) {
    var ev = evalOf(script);
    var pv = ev.predicted_v1 || ev.content_score || {};
    var factors = ev.factors || [];
    var advice = (ev.advice && ev.advice.items) || [];
    return '<section class="panel sc-eval"><div class="panel-head"><div><div class="panel-title"><span class="ico">' + LF.icon('spark', 15) + '</span>基于模型的拍摄前评估 <span class="badge badge-sm">与视频诊断同口径</span></div>' +
      '<div class="panel-sub">按你的推广信息预判内容强弱项；拍完后上传成片可对照「计划 vs 实际」</div></div>' +
      '<span class="sc-score"><b>' + U.num(pv.score, 0) + '</b><span>' + U.esc(pv.plain || pv.tier_plain || '') + '</span></span></div>' +
      '<div class="sc-eval-grid"><div class="sc-radar"><canvas id="scRadar" aria-label="内容因子雷达"></canvas></div>' +
      '<div class="sc-factors">' + factors.map(function (f) {
        return '<div class="sc-factor"><span class="sc-factor-name">' + U.esc(f.name || f.id) + '</span>' +
          '<span class="bar-track"><span class="bar-fill" style="width:' + U.clamp(f.score || 0, 0, 100) + '%"></span></span>' +
          '<span class="sc-factor-val">' + U.num(f.score, 0) + '</span></div>';
      }).join('') + '</div></div>' +
      '<div class="sc-strength-gap"><div><div class="sc-mini-title">做得好的</div>' + (ev.strengths || []).map(function (s) { return '<div class="sc-tag good">✓ ' + U.esc(s.why || s.dim) + '</div>'; }).join('') + '</div>' +
      '<div><div class="sc-mini-title">最该补的</div>' + (ev.gaps || ev.weaknesses || []).map(function (g) { return '<div class="sc-tag warn">! ' + U.esc(g.why || g.dim) + '</div>'; }).join('') + '</div></div>' +
      '<div class="sc-advice"><div class="sc-mini-title">按优先级改（' + advice.length + ' 条）</div>' + advice.map(function (a, i) {
        return '<details class="sc-adv" ' + (i < 2 ? 'open' : '') + '><summary><span class="pri pri-' + U.esc(a.priority || 'P1') + '">' + U.esc(a.priority || 'P1') + '</span><b>' + U.esc(a.title || a.category) + '</b><span class="faint">' + U.esc(a.expected_gain_range || '') + '</span></summary>' +
          '<div class="sc-adv-body"><p>' + U.esc(a.plain || '') + '</p><p><b>怎么改：</b>' + U.esc(a.fix || a.suggestion || '') + '</p>' +
          (a.rewrite_example ? '<div class="sc-adv-quote">' + U.esc(a.rewrite_example) + '</div>' : '') +
          '<p class="faint">依据：' + U.esc(a.basis || '') + ' · 置信度：' + U.esc(a.confidence || '低-中') + '</p></div></details>';
      }).join('') + '</div>' +
      '<div class="sc-eval-foot"><span class="small faint">' + U.esc(ev.consistency_note || '') + '</span></div></section>';
  }
  function sideHTML(script) {
    var mats = script.materials_checklist || [];
    if (mats && mats.items) mats = mats.items;
    var cta = script.live_cta || {};
    var comp = script.compliance || {};
    var ctaLines = asArr((cta.active && cta.active.lines) || cta.lines || []);
    return evalHTML(script) +
      '<section class="panel sc-side"><div class="panel-head"><div><div class="panel-title"><span class="ico orange">' + LF.icon('layers', 15) + '</span>镜头 / 素材清单</div></div></div>' +
      mats.map(function (m) {
        return '<div class="sc-mat"><span class="sc-mat-status ' + (m.status === '已有' ? 'ok' : 'warn') + '">' + U.esc(m.status || '') + '</span><div><b>' + U.esc(m.item) + '</b><em>' + U.esc(m.fallback || '') + '</em></div></div>';
      }).join('') +
      '<details class="sc-shots"><summary>镜头清单（' + (script.shots || []).length + ' 个镜头）</summary>' +
      (script.shots || []).map(function (s) { return '<div class="sc-shot"><b>' + s.seq + '</b><span>' + U.esc(s.time || '') + ' · ' + U.esc(s.name || s.desc) + '</span><em>' + U.esc(s.shot_size || '') + '</em></div>'; }).join('') +
      '</details></section>' +
      '<section class="panel sc-side"><div class="panel-head"><div><div class="panel-title"><span class="ico">' + LF.icon('activity', 15) + '</span>进房引导</div></div><span class="badge badge-sm">' + U.esc(cta.branch_label || '') + '</span></div>' +
      (ctaLines).map(function (l) { return '<div class="sc-cta-line">' + U.esc(l) + '</div>'; }).join('') +
      '<div class="chart-note">' + U.esc(cta.strategy || '') + '</div>' +
      (comp.hits && comp.hits.length ? '<div class="sc-compliance warn">' + LF.icon('alert', 13) + ' 合规提示：' + U.esc(comp.hits[0].term || '') + '（' + U.esc(comp.hits[0].category || '') + '）建议改为「' + U.esc((comp.hits[0].alternatives && comp.hits[0].alternatives[0]) || '更克制的表述') + '」</div>' :
        '<div class="sc-compliance ok">' + LF.icon('check', 13) + ' 未发现明显违规词；请确认活动数字与实际一致</div>') +
      '</section>';
  }
  function shellHTML(script, brief) {
    var meta = script.meta || {};
    var variants = script.variants || [];
    return '<div class="page sc-page" data-page="script"><div class="page-head"><div><div class="kicker">SCRIPT · 脚本工作台</div>' +
      '<h1 class="page-title">' + U.esc(meta.title || '我的脚本') + '</h1>' +
      '<div class="sc-meta">' + metaChips(meta) + '</div>' +
      '<div class="page-sub">按分秒拍：画面 / 台词 / 字幕 / 拍摄提示都写好了；可以逐段微调台词，再按清单准备素材。</div></div>' +
      '<div class="page-actions"><button class="btn" type="button" data-act="regen">' + LF.icon('refresh', 15) + '重新生成</button>' +
      '<button class="btn" type="button" data-act="copy">' + LF.icon('copy', 15) + '复制台词</button>' +
      '<button class="btn" type="button" data-act="download">' + LF.icon('download', 15) + '导出</button>' +
      '<button class="btn btn-primary" type="button" data-act="save">' + LF.icon('save', 15) + '保存到我的视频</button></div></div>' +
      '<div class="sc-variants"><span class="small faint">切换版本：</span>' +
      '<button class="chip active" type="button" data-variant="main">主版 · ' + U.esc(meta.duration_label || '30 秒') + '</button>' +
      variants.map(function (v) { return '<button class="chip" type="button" data-variant="' + U.esc(v.id) + '" ' + (v.available ? '' : 'disabled') + '>' + U.esc(v.label) + '</button>'; }).join('') +
      '<span class="faint small" style="margin-left:auto">' + LF.icon('info', 12) + ' 变体只改时长/拍摄条件，不改你的核心信息</span></div>' +
      '<div class="sc-layout"><div class="sc-main" id="scTimeline">' + timelineHTML(script) + '</div>' +
      '<aside class="sc-aside" id="scAside">' + sideHTML(script) + '</aside></div>' +
      '<div class="sc-bottom"><div class="note">' + LF.icon('info', 14) + ' 拍完后到「我的视频」上传成片，系统会用同一套多因子框架做实测诊断，并与这份拍摄前评估对照（计划 vs 实际）。</div>' +
      '<div class="flex gap8"><button class="btn" type="button" data-act="gotoVideos">去我的视频</button><button class="btn btn-primary" type="button" data-act="save">保存到我的视频并去拍摄</button></div></div></div>';
  }
  function emptyHTML() {
    return '<div class="page sc-page"><div class="page-head"><div><div class="kicker">SCRIPT · 脚本工作台</div><h1 class="page-title">还没有生成脚本</h1>' +
      '<div class="page-sub">先用 2–3 分钟填写本次推广信息，系统会生成可以照着拍的分秒脚本。</div></div>' +
      '<div class="page-actions"><a class="btn btn-primary" href="#/survey">' + LF.icon('edit', 15) + '填写推广信息</a></div></div>' +
      '<div class="empty" style="min-height:360px"><img src="assets/brand/empty-analysis.svg" alt="" style="width:220px;max-width:55%;margin-bottom:12px"><h3>生成你的第一条可拍脚本</h3><p>回答 8 个模块的问题，得到分秒时间轴、镜头清单、台词与拍摄提示，以及与视频诊断同口径的拍摄前评估。</p><div class="em-actions"><a class="btn btn-primary" href="#/survey">开始填写</a></div></div></div>';
  }

  /* ---------------- bind ---------------- */
  function currentVariantData() {
    if (st.activeVariant === 'main') return st.script;
    var v = (st.script.variants || []).filter(function (x) { return x.id === st.activeVariant; })[0];
    if (!v) return st.script;
    return Object.assign({}, st.script, { timeline: v.timeline, live_cta: v.live_cta, compliance: v.compliance, predicted: v.predicted, meta: Object.assign({}, st.script.meta, v.meta || {}) });
  }
  function refresh(el) {
    var script = currentVariantData();
    var brief = st.script.__brief || getBrief() || demoBrief();
    el.innerHTML = shellHTML(script, brief);
    drawCharts(el, script);
    bind(el);
  }
  function drawCharts(el, script) {
    var cv = el.querySelector('#scRadar');
    if (!cv) return;
    var ev = evalOf(st.script);
    var vals = (ev.factors || []).map(function (f) { return f.score; });
    try {
      LF.charts.radar(cv, {
        labels: ['钩子', '痛点', '证明', '机制', 'CTA'],
        values: vals.length ? vals : [50, 50, 50, 50, 50],
        height: 230, max: 100,
        compare: [60, 60, 60, 60, 60]
      });
    } catch (e) { /* noop */ }
  }
  function collectLines(script) {
    return (script.timeline || []).map(function (t) { return '【' + t.id + ' ' + t.start + '-' + t.end + 's】\n画面：' + ((t.visual && t.visual.action) || '') + '\n台词：' + t.voiceover + '\n字幕：' + t.subtitle; }).join('\n\n');
  }
  function save(goVideos) {
    var script = currentVariantData();
    script.__brief = st.script.__brief || getBrief() || demoBrief();
    try { document.dispatchEvent(new CustomEvent('lf:script:saved', { detail: { script: script, brief: script.__brief } })); } catch (e) { /* noop */ }
    if (LF.workspace && typeof LF.workspace.saveScriptVideo === 'function') {
      LF.workspace.saveScriptVideo({ script: script, brief: script.__brief, title: (script.meta || {}).title, createProject: true })
        .then(function (res) {
          st.saving = false;
          var proj = (res && res.project) || (res && res.data && res.data.project) || null;
          LF.toast({ type: 'ok', title: '已保存到我的视频', msg: '拍摄完成后可在「我的视频」上传成片做实测诊断' });
          if (goVideos && proj) {
            if (LF.workspace.openProject) { try { LF.workspace.openProject(proj.id); return; } catch (e) { /* noop */ } }
            location.hash = '#/workspace?project=' + (proj.id || proj.project_id);
          }
        }).catch(function (err) {
          st.saving = false;
          LF.toast({ type: 'warn', title: '保存失败，已存本地', msg: (err && err.message) || '' });
          localStorage.setItem('lf.script.saved.v1', JSON.stringify({ script: script, saved_at: Date.now() }));
        });
    } else {
      try { localStorage.setItem('lf.script.saved.v1', JSON.stringify({ script: script, brief: script.__brief, saved_at: Date.now() })); } catch (e) { /* noop */ }
      LF.toast({ type: 'ok', title: '已保存到我的视频（本地）', msg: '「我的视频」模块就绪后会同步为待拍摄条目' });
      if (goVideos) location.hash = '#/workspace';
    }
  }
  function bind(el) {
    el.querySelectorAll('[data-variant]').forEach(function (b) {
      b.addEventListener('click', function () { if (b.disabled) return; st.activeVariant = b.getAttribute('data-variant'); refresh(el); });
    });
    el.querySelectorAll('.sc-voice').forEach(function (v) {
      v.addEventListener('blur', function () {
        var i = Number(v.getAttribute('data-edit'));
        if (st.script.timeline[i]) {
          st.script.timeline[i].voiceover = v.textContent.trim();
          st.script.timeline[i].subtitle = (v.textContent || '').replace(/[，。！？、,.]/g, '').slice(0, 12);
          // variant override
          if (st.activeVariant !== 'main') {
            var vd = (st.script.variants || []).filter(function (x) { return x.id === st.activeVariant; })[0];
            if (vd && vd.timeline && vd.timeline[i]) { vd.timeline[i].voiceover = v.textContent.trim(); }
          }
          saveScript(st.script);
        }
      });
    });
    el.querySelectorAll('[data-act="copy"]').forEach(function (b) { b.addEventListener('click', function () {
      U.copy(collectLines(currentVariantData())).then(function (ok) { LF.toast({ type: ok ? 'ok' : 'warn', msg: ok ? '台词已复制' : '复制失败' }); });
    }); });
    el.querySelectorAll('[data-act="download"]').forEach(function (b) { b.addEventListener('click', function () {
      var s = currentVariantData();
      var md = '# ' + ((s.meta || {}).title || '可照拍脚本') + '\n\n' + collectLines(s) + '\n\n## 进房引导\n' + ((s.live_cta && s.live_cta.primary_line) || '') + '\n\n> 本脚本由 LIVEFLOW 生成，拍摄前请确认活动信息真实有效；不承诺效果。\n';
      U.download('LIVEFLOW_script_' + U.dateLabel() + '.md', md, 'text/markdown;charset=utf-8');
      LF.toast({ type: 'ok', msg: '脚本已导出' });
    }); });
    el.querySelectorAll('[data-act="save"]').forEach(function (b) { b.addEventListener('click', function () { if (st.saving) return; st.saving = true; save(false); setTimeout(function () { st.saving = false; }, 800); }); });
    el.querySelectorAll('[data-act="gotoVideos"]').forEach(function (b) { b.addEventListener('click', function () { location.hash = '#/workspace'; }); });
    el.querySelectorAll('[data-act="regen"]').forEach(function (b) { b.addEventListener('click', function () {
      if (st.regenerating) return;
      st.regenerating = true;
      var brief = st.script.__brief || getBrief() || demoBrief();
      var s = LF.script.generate(brief, { duration: 30, seed: Date.now() % 1000 });
      s.__brief = brief;
      saveScript(s);
      st.activeVariant = 'main';
      st.regenerating = false;
      refresh(el);
      LF.toast({ type: 'ok', title: '已重新生成', msg: '台词和镜头已按模板重新组合，可继续微调' });
    }); });
  }

  /* ---------------- render ---------------- */
  function render(ctx) {
    var params = ctx.params || {};
    var saved = getSavedScript();
    var brief = getBrief();
    // API-first：后端引擎就绪时优先 /api/script/generate（失败自动回退本地引擎）
    if (LF.api && LF.api.state && LF.api.state.online && !st.apiTried) {
      st.apiTried = true;
      var useBrief = brief || demoBrief();
      ctx.el.innerHTML = '<div class="page"><div class="loading-inline" style="padding:50px 6px"><span class="spinner"></span>正在调用本机脚本引擎生成分秒脚本…</div></div>';
      LF.api.post('/api/script/generate', { brief: useBrief, options: { duration: 30 } })
        .then(function (res) {
          var d = (res && res.data) ? res.data : res;
          var s = (d && d.script) ? d.script : d;
          if (s && s.timeline) {
            if (d && d.evaluation && !s.evaluation) s.evaluation = d.evaluation;
            s.__brief = useBrief;
            saveScript(s);
          }
        }).catch(function () { /* 落回本地引擎 */ })
        .then(function () { render(ctx); });
      return;
    }
    if (params.demo === '1' || !brief) {
      if (!brief) { try { localStorage.setItem('lf.brief.v1', JSON.stringify(demoBrief())); } catch (e) { /* noop */ } }
      if (!saved || !saved.timeline) {
        st.script = LF.script.generate(demoBrief(), { duration: 30 });
        st.script.__brief = demoBrief();
        saveScript(st.script);
      }
    }
    if (!st.script) st.script = ensureScript();
    if (!st.script || !st.script.timeline) { ctx.el.innerHTML = emptyHTML(); return; }
    if (!st.script.__brief) st.script.__brief = getBrief() || demoBrief();
    ctx.el.innerHTML = shellHTML(st.script, st.script.__brief);
    drawCharts(ctx.el, st.script);
    bind(ctx.el);
    try { LF.interactions && LF.interactions.initMotion(ctx.el); } catch (e) { /* noop */ }
    if (params.scroll === 'eval' || params.scroll === 'evaluation') {
      setTimeout(function () {
        var ev = ctx.el.querySelector('.sc-eval');
        if (ev) ev.scrollIntoView({ block: 'start' });
      }, 120);
    }
  }

  LF.pages.script = { render: render };
  LF.scriptPage = { get: function () { return st.script; } };
})();
