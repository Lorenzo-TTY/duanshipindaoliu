/* LIVEFLOW Quant Studio · Round4 生成脚本（自适应量表向导，客户版） */
(function () {
  'use strict';
  var LF = window.LF;
  var U = LF.util;
  var S = LF.survey;
  var st = { state: null, mode: 'welcome', busy: false };

  function copy(key, fb) {
    var c = window.SURVEY_COPY;
    if (c) {
      try {
        if (typeof c.get === 'function') { var v = c.get(key); if (v) return v; }
        if (typeof c[key] === 'string') return c[key];
        var parts = key.split('.');
        var cur = c;
        for (var i = 0; i < parts.length && cur; i++) cur = cur[parts[i]];
        if (cur && typeof cur === 'string') return cur;
      } catch (e) { /* noop */ }
    }
    return fb;
  }
  function mode() { return LF.mode; }

  function loadState() {
    var draft = null;
    try { if (mode() && mode().getDraft) draft = mode().getDraft(); } catch (e) { /* noop */ }
    if (!draft) draft = S.load();
    if (!draft) {
      var brief = null;
      try { if (mode() && mode().getBrief) brief = mode().getBrief(); } catch (e) { /* noop */ }
      if (brief && brief.modules) {
        // rebuild a state from brief (best effort)
        draft = S.newState();
        Object.keys(brief.modules || {}).forEach(function (m) {
          var ans = (brief.modules[m] && brief.modules[m].answers) || {};
          Object.keys(ans).forEach(function (q) { if (ans[q] && ans[q].value != null) draft.answers[q] = ans[q].value; });
        });
        st.state = draft;
        return 'summary';
      }
      return null;
    }
    return draft;
  }
  function saveDraft() {
    if (!st.state) return;
    try { if (mode() && mode().saveDraft) mode().saveDraft(st.state); } catch (e) { /* noop */ }
    S.save(st.state);
  }
  function go(modeName) {
    if (modeName) st.mode = modeName;
    if (!st.mode) st.mode = 'welcome';
    var view = document.getElementById('view');
    if (view) render({ el: view, params: {}, data: LF.data, state: LF.state });
  }

  /* ---------------- welcome ---------------- */
  function welcomeHTML() {
    var brief = null;
    try { if (mode() && mode().getBrief) brief = mode().getBrief(); } catch (e) { /* noop */ }
    var draft = S.load();
    var hasDraft = !!(draft && Object.keys(draft.answers || {}).length);
    var reFill = !!(brief && brief.modules);
    var startLabel = hasDraft ? '继续填写（草稿已保存）' : (reFill ? '重新理一遍' : '开始理清（约 3 分钟）');
    return '<div class="page sv-page" data-page="survey">' +
      '<div class="sv-hero sv-hero-v3"><div class="sv-hero-copy">' +
      '<span class="sv-kicker">' + LF.icon('spark', 13) + ' 可选 · 约 3 分钟</span>' +
      '<h1 class="sv-title">不知道怎么拍？<br><em>先理清这次推广信息</em></h1>' +
      '<p class="sv-sub">用 3 分钟把产品、人群、素材与权益理一遍，系统给你一条可以照着拍的脚本。不想填也可以，随时直接上传视频做诊断。</p>' +
      '<div class="sv-facts"><div><b>8</b><span>核心问题</span></div><div><b>≤14</b><span>总屏数（含追问）</span></div><div><b>可跳过</b><span>不确定的题</span></div></div>' +
      '<div class="sv-actions"><button class="btn btn-primary btn-lg" type="button" data-start>' + LF.icon('edit', 16) + ' ' + startLabel + '</button>' +
      '<a class="btn btn-ghost btn-lg" href="#/workspace" data-exit>' + LF.icon('upload', 16) + ' 先不填，去上传视频</a></div>' +
      '<div class="sv-note">' + LF.icon('info', 14) + ' 不填也能直接上传视频做诊断。随时可以退出，已填内容会自动保存成草稿。</div>' +
      '</div>' +
      '<div class="sv-hero-art"><div class="sv-art-card"><div class="sv-art-label">完成后会得到</div><div class="sv-art-line">分秒脚本：钩子 / 产品利益 / 证明 / 权益 / 进房</div><div class="sv-art-line">镜头清单 + 台词 + 字幕 + 拍摄提示</div><div class="sv-art-line">拍摄前评估：强弱项与优先建议</div><div class="sv-art-tag">保存后可在「我的视频」当待拍脚本</div></div></div>' +
      '</div>' +
      '<div class="sv-steps">' +
      '<div class="sv-step"><span>1</span><b>回答问题</b><p>产品 / 人群 / 卖点 / 素材 / 权益 / 直播状态 / 拍摄条件</p></div>' +
      '<div class="sv-step"><span>2</span><b>确认总结</b><p>逐项检查，可点「改这题」回改；跳过项标注默认值</p></div>' +
      '<div class="sv-step"><span>3</span><b>拿脚本开拍</b><p>分秒画面/台词/字幕/拍摄提示，附镜头与素材清单</p></div>' +
      '</div></div>';
  }

  /* ---------------- question ---------------- */
  function questionHTML() {
    var cur = S.currentStep(st.state);
    var q = cur.step;
    var prog = S.progress(st.state);
    var isFollow = q.id.indexOf('.') > 0;
    var mod = S.MODULES.filter(function (m) { return m.id === (q.module || q.id.split('.')[0]); })[0] || {};
    var value = st.state.answers[q.id];
    var body = '';
    if (q.type === 'single') {
      body = '<div class="sv-options">' + (q.options || []).map(function (o) {
        var on = value === o.value;
        return '<button class="sv-option ' + (on ? 'active' : '') + '" type="button" data-answer="' + U.esc(o.value) + '">' +
          '<span class="sv-radio">' + (on ? '✓' : '') + '</span><span><b>' + U.esc(o.label) + '</b>' + (o.hint ? '<em>' + U.esc(o.hint) + '</em>' : '') + '</span></button>';
      }).join('') + '</div>';
    } else if (q.type === 'multi') {
      var vals = Array.isArray(value) ? value : (value ? [value] : []);
      body = '<div class="sv-options multi">' + (q.options || []).map(function (o) {
        var on = vals.indexOf(o.value) >= 0;
        return '<button class="sv-option ' + (on ? 'active' : '') + '" type="button" data-multi="' + U.esc(o.value) + '">' +
          '<span class="sv-check">' + (on ? '✓' : '') + '</span><span><b>' + U.esc(o.label) + '</b>' + (o.hint ? '<em>' + U.esc(o.hint) + '</em>' : '') + '</span></button>';
      }).join('') + '</div><div class="sv-hint">可多选；每一题都可以先跳过，系统会给推荐默认值。</div>';
    } else {
      body = '<textarea class="textarea sv-text" id="svText" rows="5" placeholder="' + U.esc(q.placeholder || '写下你的答案（也可以留空跳过）') + '">' + U.esc(value && typeof value === 'string' && value.indexOf('（未') !== 0 ? value : '') + '</textarea>';
    }
    var whyHTML = '<details class="sv-why"><summary>' + LF.icon('help', 13) + ' 为什么问这一题？</summary><p>' + U.esc(q.why || '帮助系统给出更贴合你生意的脚本与建议。') + '</p></details>';
    var canNext = st.state.answers[q.id] != null;
    return '<div class="page sv-page" data-page="survey"><div class="sv-wizard">' +
      '<div class="sv-progress-head"><div class="sv-progress-meta">' +
      '<span class="sv-module">' + U.esc(mod.id || '') + ' · ' + U.esc(mod.title || '') + '</span>' +
      (isFollow ? '<span class="sv-follow-tag">条件追问 · 已用 ' + prog.followup_count + '/6</span>' : '') +
      '<span class="sv-count">第 ' + (cur.index + 1) + ' / ' + cur.total + ' 题 · 追问后总数会变化</span></div>' +
      '<div class="sv-progress"><span style="width:' + prog.percent + '%"></span></div></div>' +
      '<div class="sv-card"><div class="sv-q-kicker">' + U.esc(mod.title || '') + '</div>' +
      '<h2 class="sv-q-title">' + U.esc(q.title) + '</h2>' +
      (isFollow ? '<div class="sv-q-sub">' + LF.icon('spark', 12) + ' 根据你前面的回答，系统想再确认一个信息（可跳过）。</div>' : '') +
      body + whyHTML + '</div>' +
      '<div class="sv-nav"><button class="btn" type="button" data-back ' + (cur.index === 0 ? 'disabled' : '') + '>' + LF.icon('arrowRight', 14) + ' 上一题</button>' +
      '<div class="sv-nav-right"><button class="btn btn-ghost" type="button" data-skip>跳过 / 不清楚</button>' +
      '<button class="btn btn-primary" type="button" data-next ' + (canNext ? '' : 'disabled') + '>' + (canNext ? '下一题' : '请选择或跳过') + ' ' + LF.icon('arrowRight', 14) + '</button></div></div>' +
      '<div class="sv-draft-hint">' + LF.icon('check', 12) + ' 已自动保存草稿 · 本次预计 ' + S.LIMITS.est_minutes + ' 分钟</div>' +
      '</div></div>';
  }

  /* ---------------- summary ---------------- */
  function briefCompleteness() {
    var prog = S.progress(st.state);
    var missing = prog.screen_count - prog.answered;
    return { prog: prog, missing: missing };
  }
  function summaryHTML() {
    var summary = S.summary(st.state);
    var brief = S.buildBrief(st.state);
    var prog = S.progress(st.state);
    var incomplete = prog.answered < prog.screen_count;
    return '<div class="page sv-page" data-page="survey"><div class="sv-summary">' +
      '<div class="sv-summary-head"><div><span class="sv-kicker">' + LF.icon('check', 13) + ' 最后确认</span>' +
      '<h1 class="sv-title" style="font-size:30px;margin-top:8px">这份推广信息，对吗？</h1>' +
      '<p class="sv-sub">有需要改的，点右侧「改这题」直接跳回去；标了「默认/跳过」的项是系统补的，可以保留也可以改。</p></div>' +
      '<div class="sv-summary-actions"><button class="btn" type="button" data-back-welcome>返回</button>' +
      '<button class="btn btn-primary btn-lg" type="button" data-generate ' + (incomplete ? 'disabled' : '') + '>' + LF.icon('spark', 16) + '生成我的脚本</button></div></div>' +
      (incomplete ? '<div class="sv-warn">还有 ' + (prog.screen_count - prog.answered) + ' 题没有回答；可以回去补，或直接使用系统默认值生成。</div>' : '') +
      '<div class="sv-summary-grid">' + summary.map(function (m) {
        return '<div class="sv-sum-card"><div class="sv-sum-title">' + U.esc(m.title) + '</div>' +
          m.rows.map(function (r) {
            return '<div class="sv-sum-row"><div class="sv-sum-q">' + U.esc(r.question) + (r.followup ? ' <span class="sv-tag-follow">追问</span>' : '') + '</div>' +
              '<div class="sv-sum-v">' + U.esc(r.label || '—') + (r.isDefault ? ' <span class="sv-tag">默认</span>' : '') + (r.skipped ? ' <span class="sv-tag">跳过</span>' : '') + '</div>' +
              '<button class="sv-edit" type="button" data-edit="' + U.esc(r.id) + '">改这题</button></div>';
          }).join('') + '</div>';
      }).join('') + '</div>' +
      '<div class="sv-summary-foot"><span class="small muted">共 ' + prog.screen_count + ' 屏（基础 8 + 追问 ' + prog.followup_count + '，不超过 14）；生成后可随时修改重生成。</span>' +
      '<button class="btn btn-primary" type="button" data-generate ' + (incomplete ? 'disabled' : '') + '>' + LF.icon('spark', 16) + '生成我的脚本</button></div>' +
      '</div></div>';
  }

  /* ---------------- generating ---------------- */
  function generatingHTML() {
    return '<div class="page sv-page"><div class="sv-generating"><div class="sv-loading-ring"></div>' +
      '<h2>正在按你的信息生成脚本…</h2><p>匹配内容形态与直播状态 · 生成分秒时间轴 · 镜头清单 · 拍摄前评估</p>' +
      '<div class="sv-loading-steps"><span class="on">1 读取推广信息</span><span class="on">2 生成时间轴</span><span>3 拍摄前评估</span></div></div></div>';
  }

  /* ---------------- actions ---------------- */
  function startWizard(resume) {
    if (!st.state) {
      var draft = loadState();
      if (draft && typeof draft === 'object' && !Array.isArray(draft)) st.state = draft;
      else st.state = S.newState();
    }
    if (resume && st.state && Object.keys(st.state.answers || {}).length) {
      // continue at first unanswered
      var cur = S.currentStep(st.state);
      st.state.cursor = cur.index;
    }
    st.mode = 'question';
    go();
  }
  function generate() {
    if (!st.state) return;
    st.busy = true;
    st.mode = 'generating';
    go();
    setTimeout(function () {
      try {
        var brief = S.buildBrief(st.state);
        try { if (mode() && mode().completeBrief) mode().completeBrief(brief); } catch (e) { /* noop */ }
        try { localStorage.setItem('lf.brief.v1', JSON.stringify(brief)); } catch (e) { /* noop */ }
        var script = LF.script.generate(brief, { duration: brief.modules.M8 && String((brief.modules.M8.answers.M8 || {}).value) === '60' ? 60 : 30 });
        try { if (mode() && mode().saveScript) mode().saveScript(script); } catch (e) { /* noop */ }
        try { localStorage.setItem('lf.script.current.v1', JSON.stringify(script)); } catch (e) { /* noop */ }
        LF.state.currentScript = script;
        st.busy = false;
        st.state.cursor = 0;
        location.hash = '#/script';
      } catch (err) {
        st.busy = false;
        LF.toast({ type: 'err', title: '脚本生成失败', msg: err && err.message || '请重试' });
        st.mode = 'summary';
        go();
      }
    }, 520);
  }

  function bind(ctx) {
    var el = ctx.el;
    el.querySelectorAll('[data-start]').forEach(function (b) { b.addEventListener('click', function () { startWizard(true); }); });
    el.querySelectorAll('[data-restart]').forEach(function (b) { b.addEventListener('click', function () {
      try { if (mode() && mode().restartBrief) mode().restartBrief(); } catch (e) { /* noop */ }
      S.clear(); st.state = S.newState(); startWizard(false);
    }); });
    el.querySelectorAll('[data-look]').forEach(function (b) { b.addEventListener('click', function () {
      try { if (mode() && mode().deferFirstRun) mode().deferFirstRun(); } catch (e) { /* noop */ }
      location.hash = '#/home';
    }); });
    // single option
    el.querySelectorAll('[data-answer]').forEach(function (b) {
      b.addEventListener('click', function () {
        var cur = S.currentStep(st.state);
        S.answer(st.state, cur.step.id, b.getAttribute('data-answer'));
        saveDraft(); go();
      });
    });
    // multi
    el.querySelectorAll('[data-multi]').forEach(function (b) {
      b.addEventListener('click', function () {
        var cur = S.currentStep(st.state);
        var curVals = st.state.answers[cur.step.id] || [];
        if (!Array.isArray(curVals)) curVals = curVals ? [curVals] : [];
        var v = b.getAttribute('data-multi');
        var idx = curVals.indexOf(v);
        if (idx >= 0) curVals.splice(idx, 1); else curVals.push(v);
        st.state.answers[cur.step.id] = curVals.slice();
        saveDraft(); go();
      });
    });
    var text = el.querySelector('#svText');
    if (text) {
      text.addEventListener('input', U.debounce(function () {
        var cur = S.currentStep(st.state);
        S.answer(st.state, cur.step.id, text.value.trim());
        saveDraft();
        var next = el.querySelector('[data-next]');
        if (next) { next.disabled = !text.value.trim(); next.innerHTML = (text.value.trim() ? '下一题' : '请填写或跳过') + ' ' + LF.icon('arrowRight', 14); }
      }, 120));
    }
    el.querySelectorAll('[data-next]').forEach(function (b) { b.addEventListener('click', function () {
      var cur = S.currentStep(st.state);
      if (S.isComplete(st.state)) { st.mode = 'summary'; } else { st.state.cursor = cur.index + 1; saveDraft(); }
      go();
    }); });
    el.querySelectorAll('[data-back]').forEach(function (b) { if (!b.disabled) b.addEventListener('click', function () { S.back(st.state); saveDraft(); go(); }); });
    el.querySelectorAll('[data-skip]').forEach(function (b) { b.addEventListener('click', function () {
      var cur = S.currentStep(st.state);
      S.skip(st.state, cur.step.id);
      saveDraft();
      if (S.isComplete(st.state)) st.mode = 'summary';
      go();
    }); });
    el.querySelectorAll('[data-back-welcome]').forEach(function (b) { b.addEventListener('click', function () { st.mode = 'welcome'; go(); }); });
    el.querySelectorAll('[data-exit]').forEach(function (b) { b.addEventListener('click', function () { location.hash = '#/workspace'; }); });
    el.querySelectorAll('[data-edit]').forEach(function (b) { b.addEventListener('click', function () { S.goto(st.state, b.getAttribute('data-edit')); saveDraft(); startWizard(false); }); });
    el.querySelectorAll('[data-generate]').forEach(function (b) { if (!b.disabled) b.addEventListener('click', generate); });
  }

  /* ---------------- render ---------------- */
  function render(ctx) {
    var params = ctx.params || {};
    var brief = null;
    try { if (mode() && mode().getBrief) brief = mode().getBrief(); } catch (e) { /* noop */ }
    if (st.state == null) {
      var loaded = loadState();
      if (loaded && typeof loaded === 'object' && loaded.answers) { st.state = loaded; if (Object.keys(loaded.answers).length) st.mode = 'question'; }
      else if (brief && brief.modules) { st.state = S.newState(); st.mode = 'welcome'; }
      else st.state = S.newState();
    }
    // deep links / screenshots
    if (params.demo === 'welcome' || params.welcome === '1') { st.mode = 'welcome'; }
    else if (params.demo === 'q') { st.state = S.demoState('q'); st.mode = 'question'; }
    else if (params.demo === 'followup') { st.state = S.demoState('followup'); st.state.cursor = 8; st.mode = 'question'; }
    else if (params.demo === 'summary') { st.state = S.demoState('summary'); st.mode = 'summary'; }
    else if (params.restart === '1') { S.clear(); st.state = S.newState(); st.mode = 'welcome'; }
    if (st.mode === 'welcome') ctx.el.innerHTML = welcomeHTML();
    else if (st.mode === 'question') ctx.el.innerHTML = questionHTML();
    else if (st.mode === 'summary') ctx.el.innerHTML = summaryHTML();
    else ctx.el.innerHTML = generatingHTML();
    bind(ctx);
    try { LF.interactions && LF.interactions.initMotion(ctx.el); } catch (e) { /* noop */ }
  }

  LF.pages.survey = { render: render };
  LF.surveyWizard = { start: startWizard, loadState: loadState, getState: function () { return st.state; } };
})();
