/* LIVEFLOW v3.0 · 帮我看看（skill + 提示词对话；可带当前视频上下文）
 * 契约：POST /api/chat {message|messages, video_id?, diagnosis_id?, preset?, provider?}
 * 返回：{reply, evidence[], context_used, preset, mode}（customer 已脱敏）
 * 无后端/无 Key 时：本地规则兜底，永不为空；历史按视频存 localStorage。
 */
(function () {
  'use strict';
  var LF = window.LF;
  var U = LF.util;
  var STORE = 'lf.chat.v1';
  var PRESETS_FALLBACK = [
    { id: 'why_no_enter', label: '这条视频为什么没把人带进直播间？' },
    { id: 'top3_fix', label: '按内置方法给 3 条最值得改的' },
    { id: 'compare_last', label: '和我上一次版本比，哪里变好了？' },
    { id: 'score_meaning', label: '这个分数是怎么来的？对我有什么用？' }
  ];
  var ST = { presetList: null, pending: false };

  function esc(s) { return U.esc(s == null ? '' : String(s)); }
  function isProviderMode() { try { return !!(LF.mode && LF.mode.isProvider && LF.mode.isProvider()); } catch (e) { return false; } }
  function params() { try { return LF.state && LF.state.params || {}; } catch (e) { return {}; } }
  function chatStore() {
    try { return JSON.parse(localStorage.getItem(STORE) || '{}') || {}; } catch (e) { return {}; }
  }
  function saveChat(key, msgs) {
    try { var all = chatStore(); all[key] = (msgs || []).slice(-20); localStorage.setItem(STORE, JSON.stringify(all)); } catch (e) { /* noop */ }
  }
  function req(url, opts, timeout) {
    opts = opts || {};
    return new Promise(function (resolve, reject) {
      var xhr = new XMLHttpRequest();
      xhr.open(opts.method || 'GET', url, true);
      xhr.timeout = timeout || 30000;
      try { xhr.setRequestHeader('Accept', 'application/json'); } catch (e) { /* noop */ }
      if (opts.body) { try { xhr.setRequestHeader('Content-Type', 'application/json'); } catch (e) { /* noop */ } }
      var apiKey = ''; try { apiKey = localStorage.getItem('lf.deepseek.key.v1') || ''; } catch (e) { /* noop */ }
      if (apiKey) { try { xhr.setRequestHeader('X-DeepSeek-Key', apiKey); } catch (e) { /* noop */ } }
      xhr.onload = function () {
        var data = null; try { data = JSON.parse(xhr.responseText || 'null'); } catch (e) { data = null; }
        if (xhr.status >= 200 && xhr.status < 300) resolve(data);
        else reject({ status: xhr.status, data: data });
      };
      xhr.onerror = function () { reject({ status: 0 }); };
      xhr.ontimeout = function () { reject({ status: 0, timeout: true }); };
      xhr.send(opts.body ? JSON.stringify(opts.body) : null);
    });
  }
  function listVideos() {
    if (LF.videos && LF.videos.listVideos) return LF.videos.listVideos({ limit: 50 });
    return req('/api/videos').then(function (d) {
      var arr = (d && d.data && (d.data.videos || d.data.items)) || [];
      return arr;
    }).catch(function () { return []; });
  }
  function contextKey(video, diagnosisId) { return (video && video.video_id || 'none') + '|' + (diagnosisId || ''); }
  function offlineReply(question, video) {
    var a = (video && video.analysis) || {};
    var text = '';
    if (video && a.score) {
      text = '先看结论：这条视频在「把人带进直播间」上的综合表现是 ' + Math.round(a.score * 10) / 10 + ' 分（' + (a.tier_label || a.tier || '待完整分析') + '）。\n\n' +
        '如果要继续优化，优先按这个顺序改：\n1) 开头 3 秒先说清「谁、什么问题、看这条能得到什么」；\n2) 中间补一个可验证的画面证据（上脸对比 / 纸巾按压 / 下班镜头）；\n3) 结尾给具体进房动作（今晚 8 点开播，点预约）。';
    } else {
      text = '我先把这类视频的判断标准说清楚，再对照你的视频看：\n\n' +
        '一条导流短视频能不能把人带进直播间，主要看三件事：\n1) 开头 3 秒有没有让目标人群停下来；\n2) 卖点有没有一个看得见的证据；\n3) 结尾有没有具体的进房理由和动作。\n\n' +
        '你把视频传到「我的视频」并点「诊断」，我就能对着这条视频的具体画面对你说哪里该改。';
    }
    return text + '\n\n（当前未连接 AI 服务，以上是内置方法的离线回答；配置 DeepSeek 后可获得更个性化的分析。）';
  }
  function videoCtx(params) {
    var vid = params.video || '';
    if (!vid) return Promise.resolve(null);
    return listVideos().then(function (arr) {
      for (var i = 0; i < (arr || []).length; i++) if (arr[i].video_id === vid) return arr[i];
      if (LF.videos && LF.videos.findLocalVideo) return LF.videos.findLocalVideo(vid);
      return null;
    }).catch(function () { return null; });
  }
  function loadPresets() {
    if (ST.presetList) return Promise.resolve(ST.presetList);
    return req('/api/chat/presets', {}, 6000).then(function (d) {
      var arr = (d && d.data && (d.data.presets || d.data.items)) || (d && d.presets) || [];
      arr = (arr || []).map(function (x) {
        return { id: x.id || x.preset || x.key, label: x.label || x.title || x.text || x.id };
      }).filter(function (x) { return x.id && x.label; });
      ST.presetList = arr.length ? arr.slice(0, 4) : PRESETS_FALLBACK;
      return ST.presetList;
    }).catch(function () { ST.presetList = PRESETS_FALLBACK; return ST.presetList; });
  }

  function msgHTML(m) {
    var isUser = m.role === 'user';
    return '<div class="as-msg ' + (isUser ? 'is-user' : 'is-ai') + '">' +
      (isUser ? '' : '<div class="as-avatar">' + LF.icon('spark', 15) + '</div>') +
      '<div class="as-bubble"><div class="as-text">' + esc(m.text).replace(/\n/g, '<br>') + '</div>' +
      (!isUser && m.evidence && m.evidence.length ? '<details class="as-evidence"><summary>依据 · ' + m.evidence.length + ' 条</summary><ul>' +
        m.evidence.map(function (e) { return '<li>' + esc(e.title || e.label || '') + (e.detail ? '：' + esc(e.detail) : '') + '</li>'; }).join('') + '</ul></details>' : '') +
      '</div></div>';
  }
  function chatHTML(messages, presetChips) {
    return '<div class="as-chat" id="asChat">' +
      (messages.length ? messages.map(msgHTML).join('') :
        '<div class="as-empty"><div class="as-empty-ico">' + LF.icon('assistant', 22) + '</div>' +
        '<b>把问题说出来，我按内置的导流方法帮你判断</b>' +
        '<p>可以从下面选一个开始，也可以直接打字问。</p></div>') +
      '</div>' +
      '<div class="as-presets" id="asPresets">' + presetChips.map(function (p) {
        return '<button type="button" class="as-preset" data-preset="' + esc(p.id) + '">' + esc(p.label) + '</button>';
      }).join('') + '</div>' +
      '<form class="as-input" id="asForm"><textarea class="input as-textarea" id="asInput" rows="2" placeholder="问点什么，比如：这条视频为什么没把人带进直播间？"></textarea>' +
      '<button class="btn btn-primary as-send" type="submit" id="asSend">发送</button></form>' +
      '<p class="as-note">' + LF.icon('info', 13) + ' AI 回答用于内容诊断参考，不承诺成交 / ROI；依据可展开。</p>';
  }

  function render(ctx) {
    var p = ctx.params || {};
    var el = ctx.el;
    el.innerHTML = '<div class="page v3-assistant" data-page="assistant">' +
      '<header class="as-head"><div class="as-head-main"><h1>帮我看看</h1>' +
      '<p>把这条视频或你的想法发给我，我按内置的导流方法帮你判断效果、给出可执行的优化建议。</p></div></header>' +
      '<div class="as-context" id="asContext"></div>' +
      '<div class="as-body" id="asBody"><div class="as-loading">正在准备对话…</div></div></div>';

    var pendingAsk = p.ask ? decodeURIComponent(p.ask) : '';
    Promise.all([videoCtx(p), loadPresets()]).then(function (res) {
      var video = res[0], presets = res[1] || PRESETS_FALLBACK;
      var key = contextKey(video, p.diagnosis || '');
      var stored = chatStore()[key] || [];
      var messages = stored.slice();
      var contextHTML = '<div class="as-ctx-inner">' +
        '<span class="as-ctx-label">当前上下文</span>' +
        '<select class="select as-ctx-select" id="asVideoSelect">' +
        '<option value="">不指定视频（通用咨询）</option></select>' +
        (video ? '<span class="as-ctx-chip">' + LF.icon('play', 13) + ' ' + esc(video.name || '当前视频') + '</span>' : '') +
        (video ? '<a class="as-ctx-link" href="#/diagnose?video=' + encodeURIComponent(video.video_id) + '">查看诊断 →</a>' : '') +
        '</div>';
      el.querySelector('#asContext').innerHTML = contextHTML;
      // 视频下拉（不阻塞首屏）
      listVideos().then(function (videos) {
        var sel = el.querySelector('#asVideoSelect');
        if (!sel) return;
        (videos || []).forEach(function (v) {
          var o = document.createElement('option');
          o.value = v.video_id;
          o.textContent = v.name || (v.path || '').split('/').pop() || v.video_id;
          if (video && video.video_id === v.video_id) o.selected = true;
          sel.appendChild(o);
        });
        sel.addEventListener('change', function () {
          var vid = sel.value;
          if (!vid) { location.hash = '#/assistant'; return; }
          location.hash = '#/assistant?video=' + encodeURIComponent(vid);
        });
      });
      var body = el.querySelector('#asBody');
      body.innerHTML = chatHTML(messages, presets);
      bindChat(el, ctx, video, p, messages, key, presets);
      if (pendingAsk) setTimeout(function () { send(pendingAsk, null); }, 120);
    }).catch(function (e) {
      var body = el.querySelector('#asBody');
      if (body) body.innerHTML = '<div class="as-error">对话初始化失败，请刷新重试。</div>';
    });

    function send(text, presetId) {
      if (ST.pending) return;
      var body = el.querySelector('#asBody');
      if (!body) return;
      var video = ctx._video || null;
      // 从 DOM/上下文取当前视频（切换后 hash 会重渲染，默认即当前）
      var sel = el.querySelector('#asVideoSelect');
      var vid = sel ? sel.value : (p.video || '');
      var msgs = (ctx._messages || []).slice();
      msgs.push({ role: 'user', text: text });
      ctx._messages = msgs;
      saveChat(ctx._key || contextKey(null, ''), msgs);
      body.innerHTML = chatHTML(msgs, ctx._presets || PRESETS_FALLBACK) + '<div class="as-typing" id="asTyping">正在按内置方法分析…</div>';
      bindChat(el, ctx, video, p, msgs, ctx._key, ctx._presets);
      ST.pending = true;
      var payload = { message: text, mode: 'customer' };
      if (presetId) payload.preset = presetId;
      if (vid) payload.video_id = vid;
      if (p.diagnosis) payload.diagnosis_id = p.diagnosis;
      if (isProviderMode()) payload.provider = true;
      req('/api/chat', { method: 'POST', body: payload }, 45000).then(function (d) {
        var data = (d && d.data) || d || {};
        var reply = data.reply || data.message || '';
        var evidence = data.evidence || [];
        if (!reply) throw new Error('EMPTY');
        return { reply: reply, evidence: evidence };
      }).catch(function () {
        return { reply: offlineReply(text, video), evidence: [] };
      }).then(function (out) {
        ST.pending = false;
        var mm = (ctx._messages || []).slice();
        mm.push({ role: 'assistant', text: out.reply, evidence: out.evidence });
        ctx._messages = mm;
        saveChat(ctx._key || contextKey(null, ''), mm);
        var b2 = el.querySelector('#asBody');
        if (b2) { b2.innerHTML = chatHTML(mm, ctx._presets || PRESETS_FALLBACK); bindChat(el, ctx, video, p, mm, ctx._key, ctx._presets); }
        var chat = el.querySelector('#asChat');
        if (chat) chat.scrollTop = chat.scrollHeight;
      });
    }
    ctx._send = send;
  }

  function bindChat(el, ctx, video, p, messages, key, presets) {
    ctx._video = video;
    ctx._messages = messages;
    ctx._key = key;
    ctx._presets = presets;
    var form = el.querySelector('#asForm');
    if (form) form.addEventListener('submit', function (e) {
      e.preventDefault();
      var input = el.querySelector('#asInput');
      var q = (input && input.value || '').trim();
      if (!q) { LF.toast && LF.toast({ type: 'warn', msg: '先写下想問的问题' }); if (input) input.focus(); return; }
      input.value = '';
      ctx._send(q, null);
    });
    var chips = el.querySelectorAll('[data-preset]');
    for (var i = 0; i < chips.length; i++) {
      (function (c) {
        c.addEventListener('click', function () {
          var id = c.getAttribute('data-preset');
          var label = c.textContent || '';
          ctx._send(label, id);
        });
      })(chips[i]);
    }
  }

  LF.pages.assistant = { render: render };
})();
