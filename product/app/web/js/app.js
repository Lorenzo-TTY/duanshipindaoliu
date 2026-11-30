/* =============================================================================
   LIVEFLOW Quant Studio · app.js
   Shell: icons / utilities / hash router / nav / status / toast / modal / drawer
   Boot: API probe → data load (fallback first, API wins) → render page.
   ========================================================================== */
(function () {
  'use strict';
  var LF = (window.LF = window.LF || {});
  LF.pages = LF.pages || {};

  /* ================================================================== icons */
  var ICON_PATHS = {
    dashboard: '<rect x="3" y="3" width="7.5" height="7.5" rx="1.6"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.6"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.6"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.6"/>',
    analyze: '<rect x="2.5" y="4" width="19" height="16" rx="3"/><path d="M10 8.8l5.2 3.2-5.2 3.2z"/>',
    cases: '<path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 12.5l9 5 9-5"/><path d="M3 17l9 5 9-5"/>',
    model: '<circle cx="5.5" cy="6" r="2.2"/><circle cx="5.5" cy="18" r="2.2"/><circle cx="18.5" cy="12" r="2.2"/><path d="M7.7 6.8c4 1 5.5 2.6 8.6 4.2M7.7 17.2c4-1 5.5-2.6 8.6-4.2"/>',
    assistant: '<path d="M4 5.5h16a1.5 1.5 0 0 1 1.5 1.5v8.5a1.5 1.5 0 0 1-1.5 1.5H9l-5 3.5v-3.5H4a1.5 1.5 0 0 1-1.5-1.5V7A1.5 1.5 0 0 1 4 5.5z"/><path d="M12 8.5l.9 2.1 2.1.9-2.1.9-.9 2.1-.9-2.1-2.1-.9 2.1-.9z"/>',
    skill: '<circle cx="12" cy="9" r="5.2"/><path d="M8.2 13.4L7 21l5-2.4 5 2.4-1.2-7.6"/><path d="M10 9l1.5 1.5L14.5 7.5"/>',
    settings: '<circle cx="12" cy="12" r="3.2"/><path d="M19.4 13.5a7.9 7.9 0 0 0 0-3l2-1.5-2-3.4-2.3 1a7.7 7.7 0 0 0-2.6-1.5L14.1 2h-4l-.4 2.5A7.7 7.7 0 0 0 7 6.1l-2.3-1-2 3.4 2 1.5a7.9 7.9 0 0 0 0 3l-2 1.5 2 3.4 2.3-1a7.7 7.7 0 0 0 2.6 1.5l.4 2.5h4l.4-2.5a7.7 7.7 0 0 0 2.6-1.5l2.3 1 2-3.4z"/>',
    refresh: '<path d="M20 11a8 8 0 0 0-13.7-4.9L4 8.5"/><path d="M4 4.5v4h4"/><path d="M4 13a8 8 0 0 0 13.7 4.9L20 15.5"/><path d="M20 19.5v-4h-4"/>',
    help: '<circle cx="12" cy="12" r="9"/><path d="M9.2 9.2A2.9 2.9 0 0 1 14.8 10c0 1.9-2.8 2.3-2.8 4"/><circle cx="12" cy="17.2" r=".9" fill="currentColor" stroke="none"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    upload: '<path d="M12 16V4"/><path d="M7.5 8.5L12 4l4.5 4.5"/><path d="M4 16v2.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V16"/>',
    edit: '<path d="M15.2 4.3l4.5 4.5L8.9 19.6 4 20.5l.9-4.9L15.2 4.3z"/><path d="M13.2 6.3l4.5 4.5"/>',
    chat: '<path d="M20.5 12.2c0 4-3.8 7.2-8.5 7.2-1 0-2-.1-2.9-.4L4 21l1.2-3.6A6.7 6.7 0 0 1 3.5 12c0-4 3.8-7.2 8.5-7.2s8.5 3.2 8.5 7.4z"/><path d="M8.5 12h.01M12 12h.01M15.5 12h.01"/>',
    layers: '<path d="M12 3l9 4.8-9 4.8-9-4.8L12 3z"/><path d="M3 12.2l9 4.8 9-4.8"/><path d="M3 16.8l9 4.8 9-4.8"/>',
    target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/>',
    check: '<circle cx="12" cy="12" r="9"/><path d="M7.8 12.2l2.8 2.8 5.6-5.8"/>',
    award: '<circle cx="12" cy="9" r="5.5"/><path d="M8.5 13.5L7 21l5-2.6L17 21l-1.5-7.5"/><path d="M10.2 9l1.3 1.4 2.4-2.6"/>',
    grid: '<rect x="3.5" y="3.5" width="5" height="5" rx="1"/><rect x="10" y="3.5" width="5" height="5" rx="1"/><rect x="16.5" y="3.5" width="4" height="5" rx="1"/><rect x="3.5" y="10" width="5" height="5" rx="1"/><rect x="10" y="10" width="5" height="5" rx="1"/><rect x="16.5" y="10" width="4" height="5" rx="1"/><rect x="3.5" y="16.5" width="5" height="4" rx="1"/><rect x="10" y="16.5" width="5" height="4" rx="1"/><rect x="16.5" y="16.5" width="4" height="4" rx="1"/>',
    activity: '<path d="M3 12h3.5l2.5-6.5 4.5 13 2.5-6.5H21"/>',
    download: '<path d="M12 4v11"/><path d="M7.5 10.5L12 15l4.5-4.5"/><path d="M4 17v1.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V17"/>',
    arrowRight: '<path d="M4 12h15"/><path d="M13.5 6.5L19.5 12l-6 5.5"/>',
    arrowUpRight: '<path d="M7 17L17 7"/><path d="M8 7h9v9"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5"/><circle cx="12" cy="7.8" r="1.1" fill="currentColor" stroke="none"/>',
    alert: '<path d="M12 3.5L21.5 20h-19L12 3.5z"/><path d="M12 9.5v4.5"/><circle cx="12" cy="17" r="1" fill="currentColor" stroke="none"/>',
    spark: '<path d="M12 3l1.6 4.6L18 9.2l-4.4 1.6L12 15.4l-1.6-4.6L6 9.2l4.4-1.6z"/><path d="M18.5 14l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>',
    play: '<path d="M8 5.5v13l11-6.5z"/>',
    pause: '<path d="M8.5 5.5v13M15.5 5.5v13"/>',
    workspace: '<path d="M3 7.5A1.5 1.5 0 0 1 4.5 6H9l2 2.2h8.5A1.5 1.5 0 0 1 21 9.7v9.8a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 19.5z"/><path d="M3 10h18"/>',
    file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 16.5h4"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    filter: '<path d="M4 5h16l-6.2 7.4V19l-3.6 2v-8.6z"/>',
    external: '<path d="M14 4h6v6"/><path d="M20 4L11 13"/><path d="M18 14v4.5A1.5 1.5 0 0 1 16.5 20h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10"/>',
    copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 5.5v-1a1 1 0 0 0-1-1h-9a1 1 0 0 0-1 1v9a1 1 0 0 0 1 1h1"/>',
    send: '<path d="M21 3L10.5 13.5"/><path d="M21 3l-6.6 18-3.9-7.5L3 9.6z"/>',
    tool: '<path d="M14.7 6.3a4.6 4.6 0 0 0-6 6L4 17l3 3 4.7-4.7a4.6 4.6 0 0 0 6-6l-3.1 3.1-2.9-2.9z"/>',
    brain: '<path d="M9.5 4.5A3.5 3.5 0 0 0 6 8v.4A3.6 3.6 0 0 0 4.5 11.5c0 1 .4 1.9 1 2.6A3.6 3.6 0 0 0 8 19.6c.4.3 1 .4 1.5.4V4.5z"/><path d="M14.5 4.5A3.5 3.5 0 0 1 18 8v.4a3.6 3.6 0 0 1 1.5 3.1c0 1-.4 1.9-1 2.6a3.6 3.6 0 0 1-2.5 5.5c-.4.3-1 .4-1.5.4V4.5z"/>',
    database: '<ellipse cx="12" cy="5.5" rx="8" ry="3"/><path d="M4 5.5v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/><path d="M4 11.5v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
    shield: '<path d="M12 3l8 3v5c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10V6z"/><path d="M8.5 12l2.3 2.3 4.7-4.8"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15.5H6.5A2.5 2.5 0 0 0 4 21z"/><path d="M4 18.5A2.5 2.5 0 0 1 6.5 16H20"/>',
    code: '<path d="M8 8l-4.5 4L8 16"/><path d="M16 8l4.5 4L16 16"/><path d="M13.5 5l-3 14"/>',
    chart: '<path d="M3 20h18"/><rect x="5" y="11" width="3.2" height="6" rx="1"/><rect x="10.4" y="6.5" width="3.2" height="10.5" rx="1"/><rect x="15.8" y="9" width="3.2" height="8" rx="1"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5.2l3.2 2"/>',
    zap: '<path d="M13 2L4.5 13.5H11L10 22l8.5-11.5H12z"/>',
    lock: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
    trash: '<path d="M4 7h16"/><path d="M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/><path d="M6 7l1 12a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1l1-12"/><path d="M10 11v5M14 11v5"/>',
    save: '<path d="M5 3.5h11L20.5 8v12a.5.5 0 0 1-.5.5H4a.5.5 0 0 1-.5-.5V4a.5.5 0 0 1 .5-.5z"/><path d="M7 3.5V9h8V3.5"/><rect x="7" y="13" width="10" height="7"/>',
    users: '<circle cx="9" cy="8.5" r="3.5"/><path d="M3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/><path d="M16 5.2A3.5 3.5 0 0 1 16 12"/><path d="M18 14.8c1.8.9 3 2.7 3 5.2"/>'
  };
  function icon(name, size) {
    var p = ICON_PATHS[name] || ICON_PATHS.info;
    return '<svg viewBox="0 0 24 24" width="' + (size || 18) + '" height="' + (size || 18) + '" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' + p + '</svg>';
  }
  LF.icon = icon;
  LF.icons = ICON_PATHS;

  /* ================================================================== utils */
  var util = (LF.util = LF.util || {});
  util.esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };
  util.num = function (v, digits, dash) {
    if (v === null || v === undefined || v === '' || isNaN(Number(v))) return dash === undefined ? '—' : dash;
    return Number(v).toFixed(digits == null ? 2 : digits);
  };
  util.int = function (v) {
    if (v === null || v === undefined || v === '' || isNaN(Number(v))) return '—';
    return String(Math.round(Number(v)));
  };
  util.pct = function (v, digits) {
    if (v == null || isNaN(Number(v))) return '—';
    var x = Number(v);
    if (x <= 1.0001) x = x * 100;
    return x.toFixed(digits == null ? 1 : digits) + '%';
  };
  util.signed = function (v, digits) {
    if (v == null || isNaN(Number(v))) return '—';
    var n = Number(v);
    return (n > 0 ? '+' : '') + n.toFixed(digits == null ? 1 : digits);
  };
  util.clamp = function (v, a, b) { return Math.max(a, Math.min(b, v)); };
  util.debounce = function (fn, ms) {
    var t = null;
    return function () {
      var args = arguments, self = this;
      clearTimeout(t);
      t = setTimeout(function () { fn.apply(self, args); }, ms || 180);
    };
  };
  util.download = function (filename, content, mime) {
    try {
      var blob = new Blob([content], { type: mime || 'text/plain;charset=utf-8' });
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = filename;
      a.style.display = 'none';
      document.body.appendChild(a);
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
      return true;
    } catch (e) { return false; }
  };
  util.copy = function (text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(function () { return true; }).catch(function () { return legacyCopy(text); });
    }
    return Promise.resolve(legacyCopy(text));
  };
  function legacyCopy(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      var ok = document.execCommand('copy'); ta.remove(); return ok;
    } catch (e) { return false; }
  }
  util.now = function () {
    var d = new Date();
    function p(n) { return (n < 10 ? '0' : '') + n; }
    return p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
  };
  util.dateLabel = function () {
    var d = new Date();
    return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
  };
  util.pctColor = function (v) { return v >= 70 ? 'var(--green)' : v >= 50 ? 'var(--cyan)' : v >= 35 ? 'var(--yellow)' : 'var(--orange)'; };

  /* markdown-lite renderer (report preview / chat) */
  util.md = function (text) {
    if (!text) return '';
    var src = String(text).replace(/\r\n/g, '\n');
    var lines = src.split('\n');
    var out = [], listType = null, inTable = false, tableRows = [];
    function closeList() { if (listType) { out.push('</' + listType + '>'); listType = null; } }
    function flushTable() {
      if (!inTable) return;
      inTable = false;
      var rows = tableRows.filter(function (r) { return !/^\s*\|?[\s:\-|]+\|?\s*$/.test(r); });
      if (!rows.length) { tableRows = []; return; }
      var html = '<table>';
      rows.forEach(function (r, ri) {
        var cells = r.replace(/^\s*\|/, '').replace(/\|\s*$/, '').split('|').map(function (c) { return inline(c.trim()); });
        html += '<tr>' + cells.map(function (c) { return (ri === 0 ? '<th>' : '<td>') + c + (ri === 0 ? '</th>' : '</td>'); }).join('') + '</tr>';
      });
      html += '</table>';
      out.push(html);
      tableRows = [];
    }
    function inline(s) {
      s = util.esc(s);
      s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
      s = s.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
      s = s.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '$1');
      return s;
    }
    for (var i = 0; i < lines.length; i++) {
      var ln = lines[i];
      if (/^\s*\|/.test(ln)) { closeList(); inTable = true; tableRows.push(ln); continue; }
      if (inTable) flushTable();
      if (/^\s*$/.test(ln)) { closeList(); continue; }
      var m;
      if ((m = ln.match(/^(#{1,4})\s+(.*)$/))) {
        closeList();
        var lvl = Math.min(4, m[1].length);
        out.push('<h' + lvl + '>' + inline(m[2]) + '</h' + lvl + '>');
      } else if (/^\s*[-*]\s+/.test(ln)) {
        if (listType !== 'ul') { closeList(); out.push('<ul>'); listType = 'ul'; }
        out.push('<li>' + inline(ln.replace(/^\s*[-*]\s+/, '')) + '</li>');
      } else if (/^\s*\d+[.)]\s+/.test(ln)) {
        if (listType !== 'ol') { closeList(); out.push('<ol>'); listType = 'ol'; }
        out.push('<li>' + inline(ln.replace(/^\s*\d+[.)]\s+/, '')) + '</li>');
      } else if (/^\s*>\s?/.test(ln)) {
        closeList(); out.push('<blockquote>' + inline(ln.replace(/^\s*>\s?/, '')) + '</blockquote>');
      } else if (/^\s*[-*_]{3,}\s*$/.test(ln)) {
        closeList(); out.push('<hr>');
      } else {
        closeList(); out.push('<p>' + inline(ln) + '</p>');
      }
    }
    closeList(); flushTable();
    return out.join('');
  };

  /* ================================================================== state */
  var state = (LF.state = {
    data: {
      samples: [], model: {}, skill: {}, workbench: {}, meta: {}, frozen: {}, cases: {}
    },
    page: 'dashboard',
    params: {},
    booting: true,
    errors: [],
    apiTried: false
  });
  LF.data = state.data;

  var PAGE_META = {
    home: { title: '首页', kicker: 'HOME', sub: '每条视频，都把该讲清楚的讲清楚' },
    survey: { title: '量表填写', kicker: '可选 · 约 3 分钟', sub: '不知道怎么拍？先理清产品、人群、素材与权益，再生成可照拍的脚本' },
    diagnose: { title: '视频诊断', kicker: 'DIAGNOSE', sub: '这条视频的结论、关键原因和优先修改建议' },
    video: { title: '视频拆解', kicker: 'VIDEO', sub: '素材索引、时间轴、关键帧与全文都在这里' },
    script: { title: '脚本工作台', kicker: 'SCRIPT', sub: '按分秒拍摄的脚本、镜头与素材清单，以及基于模型的拍摄前评估' },
    dashboard: { title: '工作台', kicker: 'WORKBENCH', sub: '一屏掌握 54 条真实样本、冻结模型指标与最近诊断案例' },
    analyze: { title: '视频诊断（旧）', kicker: 'DIAGNOSIS', sub: '旧版分析页（v3 已并入 #/diagnose）' },
    cases: { title: '案例库', kicker: 'CASE LIBRARY', sub: '54 条真实样本，按批次 / 内容形态 / 导流意图 / 分档筛选' },
    workspace: { title: '我的视频', kicker: 'MY VIDEOS', sub: '拖入视频或整个文件夹，批量做导流效果诊断' },
    model: { title: '模型与口径', kicker: 'MODEL & AUDIT', sub: 'I1–I9 → 4 维度 → DEI 的结构、权重、阈值与口径审计' },
    assistant: { title: '帮我看看', kicker: 'AI', sub: '用大白话问，帮你分析脚本、视频和优化方向' },
    skill: { title: '技能与评测', kicker: 'SKILL & EVAL', sub: '内置 daoliu-quant v2.0.0-frozen：单测 / eval / DEI 对拍与品类扩展框架' },
    provider: { title: '模式与数据', kicker: 'PROVIDER', sub: '客户 / 服务商模式切换与本地数据（内部）' }
  };

  /* ============================================================ Round4 mode bridge */
  function isProvider() {
    try { return !!(LF.mode && LF.mode.isProvider && LF.mode.isProvider()); } catch (e) { return false; }
  }

  function syncThemeFromMode() {
    var provider = isProvider();
    var html = document.documentElement;
    html.dataset.theme = provider ? 'dark' : 'light';
    html.dataset.lfTheme = provider ? 'dark' : 'light';
    html.classList.toggle('provider-theme', provider);
    if (document.body) {
      document.body.classList.toggle('theme-customer', !provider);
      document.body.classList.toggle('theme-provider', provider);
      document.body.classList.toggle('lf-customer', !provider);
      document.body.classList.toggle('provider-theme', provider);
    }
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', provider ? '#0B1220' : '#FDF8F4');
    try { if (LF.charts && LF.charts.setTheme) LF.charts.setTheme(provider ? 'dark' : 'light'); } catch (e) { /* noop */ }
    // 品牌区：客户版 = 彩色标志 + 深莓 CSS 字标（保证白底对比度）；provider = 深色 logo
    var brand = document.querySelector('.brand');
    if (brand) {
      if (provider) {
        if (!brand.querySelector('img.brand-logo')) {
          brand.innerHTML = '<img class="brand-logo" src="assets/brand/logo-nav-dark.svg" alt="LIVEFLOW Quant Studio">';
        }
      } else {
        brand.innerHTML =
          '<img class="brand-mark-img" src="assets/brand/logo-mark-light-v2.svg" alt="" width="34" height="34">' +
          '<div class="brand-text brand-text-light"><strong>LIVEFLOW</strong><span>QUANT STUDIO</span></div>';
      }
    }
  }
  function customerDemoBrief() {
    var modules = {}, answers = {
      M1: { value: 'library', label: '从产品库选（粉底液）' },
      M2: { value: 'specific', label: '特定人群' }, 'M2.F1': { value: '油皮下午就暗沉脱妆', label: '油皮下午就暗沉脱妆' }, 'M2.F2': { value: 'commute', label: '通勤/上班' },
      M3: { value: 'mine', label: '我有想重点讲的卖点' }, 'M3.F1': { value: '24 小时持妆不暗沉、一秒遮瑕', label: '24 小时持妆不暗沉、一秒遮瑕' }, 'M3.F2': { value: 'cake', label: '卡粉/假面' },
      M4: { value: ['product', 'face', 'ba'], label: '产品实拍、真人上脸演示、前后对比' },
      M5: { value: ['price', 'gift'], label: '直播价/专属价、赠品/加赠' }, 'M5.F1': { value: '直播价 89、拍一发六、今晚 20:00–24:00、限量 300 单', label: '直播价 89、拍一发六、今晚 20:00–24:00' }, 'M5.F2': { value: 'price', label: '价格最低' },
      M6: { value: 'scheduled', label: '预告（稍后开播）' }, 'M6.F1': { value: '今晚 8 点', label: '今晚 8 点' },
      M7: { value: 'face', label: '真人出镜' },
      M8: { value: '30', label: '30 秒' }
    };
    ['M1', 'M2', 'M3', 'M4', 'M5', 'M6', 'M7', 'M8'].forEach(function (m) { modules[m] = { title: m, answers: {} }; });
    Object.keys(answers).forEach(function (q) { var m = q.split('.')[0]; modules[m].answers[q] = Object.assign({ question: q, skipped: false, default_applied: '' }, answers[q]); });
    return { schema_version: '2.0', completed: true, brand: '卡姿兰', category: '底妆', modules: modules, defaults_applied: [{ question: 'M5.F2', value: 'price' }], skipped: [], limits: { max_screens: 14, max_followups: 6 } };
  }
  function seedFromUrl() {
    var q; try { q = new URLSearchParams(location.search); } catch (e) { return {}; }
    var seed = q.get('seed');
    if (seed === 'complete') {
      try {
        var brief = customerDemoBrief();
        if (LF.mode && LF.mode.completeBrief) LF.mode.completeBrief(brief);
        else localStorage.setItem('lf_brief_v1', JSON.stringify(brief));
      } catch (e) { /* noop */ }
    } else if (seed === 'reset') {
      try { if (LF.mode && LF.mode.clearAllData) LF.mode.clearAllData(); localStorage.removeItem('lf_brief_v1'); localStorage.removeItem('lf_survey_draft_v1'); } catch (e) { /* noop */ }
    }
    return { open: q.get('open'), provider: q.get('provider') };
  }
  var _fontObserver = null;
  function liftSmallFonts() {
    if (isProvider()) { document.documentElement.removeAttribute('data-lf-minfont-fixed'); return; }
    var roots = [document.getElementById('view'), document.getElementById('sidebar'), document.querySelector('.topbar'), document.querySelector('.footer')];
    var fixed = 0, remain = 0, samples = [];
    var SKIP = /^(SCRIPT|STYLE|CANVAS|SVG|IMG|VIDEO|PATH|RECT|CIRCLE|LINE|POLYGON|TEXT|TSPAN)$/;
    for (var r = 0; r < roots.length; r++) {
      var root = roots[r];
      if (!root) continue;
      var els = root.querySelectorAll('*');
      for (var i = 0; i < els.length; i++) {
        var el = els[i];
        if (SKIP.test(el.tagName) || el.getAttribute('aria-hidden') === 'true') continue;
        var directText = '';
        for (var c0 = 0; c0 < el.childNodes.length; c0++) {
          if (el.childNodes[c0].nodeType === 3 && el.childNodes[c0].nodeValue.trim()) { directText += ' ' + el.childNodes[c0].nodeValue.trim(); }
        }
        directText = directText.replace(/\s+/g, ' ').trim();
        if (!directText) continue;
        var fs = 0;
        try { fs = parseFloat(window.getComputedStyle(el).fontSize) || 0; } catch (e) { fs = 0; }
        if (fs > 0 && fs < 14) {
          el.setAttribute('data-lf-font-fixed', String(fs));
          el.style.setProperty('font-size', '14px', 'important');
          fixed++;
          if (samples.length < 8) samples.push((el.tagName.toLowerCase()) + (el.className ? '.' + String(el.className).split(' ')[0] : '') + ':' + fs);
          remain++;
        } else if (fs > 0 && fs < 17 && directText.length >= 24) {
          // QA R8：长正文提升到 17px（短标签/注脚保持 14）
          el.setAttribute('data-lf-font-long', String(fs));
          el.style.setProperty('font-size', '17px', 'important');
          fixed++;
        }
      }
    }
    document.documentElement.setAttribute('data-lf-minfont-fixed', String(fixed));
    document.documentElement.setAttribute('data-lf-minfont-remain', String(remain));
    document.documentElement.setAttribute('data-lf-minfont-sample', samples.join('|'));
    try { window.__LF_FONT_AUDIT__ = { fixed: fixed, remain: remain, samples: samples }; } catch (e) { /* noop */ }
  }
  function installFontGuard() {
    if (_fontObserver || !document.body) return;
    var view = document.getElementById('view');
    if (!view || typeof MutationObserver !== 'function') return;
    var timer = null;
    _fontObserver = new MutationObserver(function () {
      if (timer) return;
      timer = setTimeout(function () { timer = null; try { liftSmallFonts(); } catch (e) { /* noop */ } }, 180);
    });
    _fontObserver.observe(view, { childList: true, subtree: true });
    setTimeout(function () { try { liftSmallFonts(); } catch (e) { /* noop */ } }, 500);
    setTimeout(function () { try { liftSmallFonts(); } catch (e) { /* noop */ } }, 900);
    setTimeout(function () { try { liftSmallFonts(); } catch (e) { /* noop */ } }, 1800);
    setTimeout(function () { try { liftSmallFonts(); } catch (e) { /* noop */ } }, 3000);
    setTimeout(function () { try { liftSmallFonts(); } catch (e) { /* noop */ } }, 5000);
  }

  function applyModeShell() {
    try { if (LF.mode && LF.mode.applyShell) LF.mode.applyShell(); } catch (e) { /* noop */ }
    syncThemeFromMode();
    try { liftSmallFonts(); } catch (e) { /* noop */ }
  }
  function pageMetaFor(name) {
    var base = PAGE_META[name] || PAGE_META.home;
    try { if (LF.mode && typeof LF.mode.pageMeta === 'function') { var m = LF.mode.pageMeta(name, base); if (m && m.title) return m; } } catch (e) { /* noop */ }
    return base;
  }

  /* provider fallback page（mode.js 未提供独立 provider 页时） */
  LF.pages.provider = LF.pages.provider || {
    render: function (ctx) {
      var provider = isProvider();
      ctx.el.innerHTML = '<div class="page" data-page="provider"><div class="page-head"><div><div class="kicker">PROVIDER · 服务商模式</div>' +
        '<h1 class="page-title">模式与数据 <span class="badge badge-purple" data-provider-only>内部</span></h1>' +
        '<div class="page-sub">客户版隐藏内部数据；服务商模式可查看案例库/模型口径/技能评测。切换只影响本机浏览器。</div></div></div>' +
        '<div class="grid grid-2"><section class="panel"><div class="panel-head"><div><div class="panel-title">' + icon('settings', 15) + ' 模式切换</div></div></div>' +
        '<div class="kv"><div class="kv-row"><span class="k">当前模式</span><span class="v">' + (provider ? '服务商（内部页面可见）' : '客户版（内部页面隐藏）') + '</span></div>' +
        '<div class="kv-row"><span class="k">客户主题</span><span class="v">浅色美妆</span></div><div class="kv-row"><span class="k">服务商主题</span><span class="v">深色</span></div></div>' +
        '<div class="flex gap8 wrap" style="margin-top:12px"><button class="btn btn-primary" type="button" data-mode="customer">切到客户模式</button>' +
        '<button class="btn" type="button" data-mode="provider">切到服务商模式</button></div></section>' +
        '<section class="panel"><div class="panel-head"><div><div class="panel-title">' + icon('database', 15) + ' 本地数据</div></div></div>' +
        '<div class="flex gap8 wrap"><button class="btn" type="button" data-clear-local>清空本地数据</button>' +
        '<button class="btn" type="button" data-restart-brief>重新填写量表</button></div>' +
        '<div class="chart-note">清空后会清理量表 brief/草稿/脚本及 DeepSeek 本地设置。</div></section></div></div>';
      ctx.el.querySelectorAll('[data-mode]').forEach(function (b) { b.addEventListener('click', function () {
        var m = b.getAttribute('data-mode');
        try {
          if (m === 'provider' && LF.mode.enterProvider) LF.mode.enterProvider({ redirect: true });
          else if (m === 'customer' && LF.mode.exitProvider) LF.mode.exitProvider({ redirect: true });
          else location.reload();
        } catch (e) { location.reload(); }
      }); });
      ctx.el.querySelectorAll('[data-clear-local]').forEach(function (b) { b.addEventListener('click', function () {
        if (!window.confirm('清空本地量表草稿、脚本、品牌与 DeepSeek 设置？')) return;
        try { if (LF.mode.clearAllData) LF.mode.clearAllData(); } catch (e) { /* noop */ }
        LF.toast({ type: 'ok', msg: '本地数据已清空' });
        setTimeout(function () { location.hash = '#/survey'; location.reload(); }, 400);
      }); });
      ctx.el.querySelectorAll('[data-restart-brief]').forEach(function (b) { b.addEventListener('click', function () {
        try { if (LF.mode.restartBrief) LF.mode.restartBrief(); } catch (e) { /* noop */ }
        location.hash = '#/survey';
      }); });
    }
  };

  /* ================================================================== toast */
  var toastWrap = null;
  LF.toast = function (opts) {
    if (typeof opts === 'string') opts = { msg: opts };
    opts = opts || {};
    if (!toastWrap) toastWrap = document.getElementById('toastWrap');
    if (!toastWrap) return;
    var el = document.createElement('div');
    var type = opts.type || 'info';
    var ico = { ok: 'check', err: 'alert', info: 'info', warn: 'alert' }[type] || 'info';
    el.className = 'toast ' + type;
    el.innerHTML = '<span class="t-ico">' + icon(ico, 17) + '</span><div>' +
      (opts.title ? '<b>' + util.esc(opts.title) + '</b>' : '') +
      '<div>' + util.esc(opts.msg || '') + '</div></div>';
    toastWrap.appendChild(el);
    var ms = opts.timeout || (type === 'err' ? 5200 : 3200);
    setTimeout(function () {
      el.classList.add('hide');
      setTimeout(function () { el.remove(); }, 320);
    }, ms);
  };

  /* ================================================================== modal */
  var modalState = { close: null };
  LF.modal = {
    open: function (opts) {
      opts = opts || {};
      var root = document.getElementById('modalRoot');
      if (!root) return;
      root.innerHTML = '';
      var wrap = document.createElement('div');
      wrap.className = 'modal';
      wrap.innerHTML =
        '<div class="modal-backdrop" data-close="1"></div>' +
        '<div class="modal-card" role="dialog" aria-modal="true" aria-label="' + util.esc(opts.title || '对话框') + '" style="' + (opts.width ? 'width:min(' + opts.width + 'px,94vw)' : '') + '">' +
        '<div class="modal-head"><div><div class="modal-title">' + (opts.icon ? icon(opts.icon, 18) : '') + util.esc(opts.title || '') + '</div>' +
        (opts.sub ? '<div class="modal-sub">' + util.esc(opts.sub) + '</div>' : '') + '</div>' +
        '<button class="icon-btn sm" type="button" data-close="1" aria-label="关闭">' + icon('close', 15) + '</button></div>' +
        '<div class="modal-body" data-body="1">' + (opts.body || '') + '</div>' +
        (opts.footer ? '<div class="modal-foot">' + opts.footer + '</div>' : '') +
        '</div>';
      root.appendChild(wrap);
      document.body.style.overflow = 'hidden';
      function close() {
        root.innerHTML = '';
        document.body.style.overflow = '';
        modalState.close = null;
        document.removeEventListener('keydown', onKey);
      }
      function onKey(e) { if (e.key === 'Escape') close(); }
      wrap.addEventListener('click', function (e) {
        var t = e.target;
        if (t && t.getAttribute && t.getAttribute('data-close')) close();
        if (t && t.closest && t.closest('[data-close]')) close();
      });
      document.addEventListener('keydown', onKey);
      modalState.close = close;
      if (opts.onMount) { try { opts.onMount(wrap, close); } catch (e) { /* noop */ } }
      var focusable = wrap.querySelector('input,textarea,select,button');
      if (focusable) focusable.focus();
      return close;
    },
    close: function () { if (modalState.close) modalState.close(); }
  };

  /* ================================================================== drawer */
  var drawerState = { close: null };
  LF.drawer = {
    open: function (opts) {
      opts = opts || {};
      var root = document.getElementById('drawerRoot');
      if (!root) return;
      root.innerHTML = '';
      var overlay = document.createElement('div');
      overlay.className = 'overlay';
      overlay.setAttribute('data-close', '1');
      var drawer = document.createElement('div');
      drawer.className = 'drawer';
      drawer.setAttribute('role', 'dialog');
      drawer.setAttribute('aria-modal', 'true');
      drawer.setAttribute('aria-label', opts.title || '详情');
      drawer.innerHTML = '<div class="drawer-head">' + (opts.head || '<div class="drawer-title">' + util.esc(opts.title || '详情') + '</div>') +
        '<button class="icon-btn" type="button" data-close="1" aria-label="关闭">' + icon('close', 18) + '</button></div>' +
        '<div class="drawer-body" data-body="1">' + (opts.body || '') + '</div>' +
        (opts.foot ? '<div class="drawer-foot">' + opts.foot + '</div>' : '');
      root.appendChild(overlay);
      root.appendChild(drawer);
      document.body.style.overflow = 'hidden';
      function close() {
        root.innerHTML = '';
        document.body.style.overflow = '';
        drawerState.close = null;
        document.removeEventListener('keydown', onKey);
      }
      function onKey(e) { if (e.key === 'Escape') close(); }
      root.addEventListener('click', function (e) {
        var t = e.target;
        if (t && t.closest && t.closest('[data-close]')) close();
      });
      document.addEventListener('keydown', onKey);
      drawerState.close = close;
      if (opts.onMount) { try { opts.onMount(drawer, close); } catch (e) { /* noop */ } }
      return close;
    },
    close: function () { if (drawerState.close) drawerState.close(); }
  };

  /* ================================================================== settings modal */
  function settingsExtraHTML() {
    var brand = {}; try { brand = JSON.parse(localStorage.getItem('lf.brand.v1') || '{}'); } catch (e) { brand = {}; }
    var provider = isProvider();
    var briefOk = false;
    try { briefOk = !!(LF.mode && LF.mode.getBrief && LF.mode.getBrief()); } catch (e) { briefOk = false; }
    return '<div class="divider"></div><div class="panel-title" style="font-size:12px;margin-bottom:8px">品牌与本地数据</div>' +
      '<div class="field"><label class="lbl">品牌 / 品类（用于脚本措辞）</label><div class="form-grid" style="gap:8px">' +
      '<input class="input" id="stBrand" placeholder="品牌名（可留空）" value="' + util.esc(brand.brand || '') + '">' +
      '<select class="select" id="stCategory"><option value="底妆"' + (brand.category === '底妆' ? ' selected' : '') + '>底妆（粉底/气垫/遮瑕）</option><option value="彩妆"' + (brand.category === '彩妆' ? ' selected' : '') + '>彩妆</option><option value="护肤"' + (brand.category === '护肤' ? ' selected' : '') + '>护肤</option></select></div></div>' +
      '<div class="kv" style="margin-top:6px"><div class="kv-row"><span class="k">当前模式</span><span class="v">' + (provider ? '服务商（内部页面可见）' : '客户版（内部页面隐藏）') + '</span></div>' +
      '<div class="kv-row"><span class="k">推广信息</span><span class="v">' + (briefOk ? '已填写' : '未填写（首启会进入量表）') + '</span></div>' +
      '<div class="kv-row"><span class="k">数据存储</span><span class="v">仅本机浏览器</span></div></div>' +
      '<div class="flex gap8 wrap" style="margin-top:10px">' +
      '<button class="btn btn-sm" type="button" data-extra="mode">' + (provider ? '切到客户模式' : '服务商模式（内部）') + '</button>' +
      '<button class="btn btn-sm" type="button" data-extra="restart">重新填写推广信息</button>' +
      '<button class="btn btn-sm" type="button" data-extra="clear">清空本地数据</button></div>' +
      '<div class="chart-note">服务商模式入口仅在此设置中提供，不在客户导航显示。</div>';
  }
  LF.openSettings = function () {
    var s = LF.api.getSettings();
    var DEFAULT_MODELS = [
      { id: 'deepseek-flash', name: 'DeepSeek-V4.1-Flash（默认）' },
      { id: 'deepseek-v4-pro', name: 'DeepSeek-V4-Pro' },
      { id: 'deepseek-chat', name: 'deepseek-chat（兼容）' },
      { id: 'deepseek-reasoner', name: 'deepseek-reasoner（兼容）' }
    ];
    var modelList = DEFAULT_MODELS;
    var curModel = s.model || 'deepseek-flash';
    var body =
      '<div class="note"><b>DeepSeek 适配</b>：对话请求经由本机后端 <code>/api/chat</code> 代理到 DeepSeek OpenAI 兼容接口；' +
      'API Key 只保存在浏览器 localStorage，随请求头发送给本机后端，不写入磁盘日志。</div>' +
      '<div class="field"><label class="lbl" for="stKey">API Key <span class="hint">未填写 → 自动使用离线规则助手</span></label>' +
      '<input class="input" id="stKey" type="password" autocomplete="off" spellcheck="false" placeholder="sk-..." value="' + util.esc(s.apiKey) + '"></div>' +
      '<div class="field"><label class="lbl" for="stBase">Base URL</label>' +
      '<input class="input" id="stBase" type="text" spellcheck="false" placeholder="https://api.deepseek.com" value="' + util.esc(s.baseUrl) + '"></div>' +
      '<div class="field"><label class="lbl" for="stModel">模型 <span class="hint">默认 DeepSeek-V4.1-Flash；可自定义</span></label>' +
      '<select class="select" id="stModel">' + modelList.map(function (m) {
        var id = m.id || m.model || m.name; var label = m.name || m.label || id;
        return '<option value="' + util.esc(id) + '"' + (curModel === id ? ' selected' : '') + '>' + util.esc(label) + '</option>';
      }).join('') + '<option value="__custom__"' + (curModel && !modelList.some(function (m) { return (m.id || m.model || m.name) === curModel; }) ? ' selected' : '') + '>自定义模型…</option></select>' +
      '<input class="input" id="stModelCustom" type="text" spellcheck="false" placeholder="输入模型 id，例如 deepseek-flash" value="' + util.esc(modelList.some(function (m) { return (m.id || m.model || m.name) === curModel; }) ? '' : curModel) + '" style="margin-top:8px;' + (modelList.some(function (m) { return (m.id || m.model || m.name) === curModel; }) ? 'display:none;' : '') + '"></div>' +
      '<div class="ds-test-row"><button class="btn btn-sm" type="button" id="stTest">' + icon('play', 14) + ' 测试连接</button>' +
      '<span class="ds-test-status" id="stTestStatus">未测试 · 保存后可用真实 Key 测延迟与模型</span></div>' +
      '<div class="kv"><div class="kv-row"><span class="k">本机 API</span><span class="v" style="color:' + (LF.api.state.online ? 'var(--green)' : 'var(--orange)') + '">' + (LF.api.state.online ? '已连接' : '离线（将使用内置数据）') + '</span></div>' +
      '<div class="kv-row"><span class="k">当前模式</span><span class="v">' + (LF.api.hasKey() ? 'DeepSeek 代理' : '离线规则助手') + '</span></div>' +
      '<div class="kv-row"><span class="k">存储位置</span><span class="v">localStorage · 浏览器本地</span></div></div>' + settingsExtraHTML();
    LF.modal.open({
      title: '设置 · DeepSeek / 模型', sub: '本地优先 · 不落盘 · 随时可清除', icon: 'settings',
      body: body,
      footer: '<button class="btn" type="button" data-act="clear">' + icon('trash', 15) + '清除配置</button>' +
        '<button class="btn btn-primary" type="button" data-act="save">' + icon('save', 15) + '保存配置</button>',
      onMount: function (wrap, close) {
        wrap.querySelector('[data-act="save"]').addEventListener('click', function () {
          var key = wrap.querySelector('#stKey').value;
          var base = wrap.querySelector('#stBase').value;
          var selModel = wrap.querySelector('#stModel');
          var model = selModel && selModel.value === '__custom__' ? (wrap.querySelector('#stModelCustom').value || '').trim() : (selModel ? selModel.value : '');
          if (!model) model = 'deepseek-flash';
          if (base && !/^https?:\/\//.test(base)) { LF.toast({ type: 'warn', msg: 'Base URL 需要以 http(s):// 开头' }); return; }
          LF.api.saveSettings({ apiKey: key, baseUrl: base, model: model });
          LF.toast({ type: 'ok', title: '配置已保存', msg: key ? '已启用 DeepSeek 代理模式（下次对话生效）' : '未填写 Key：将使用离线规则助手' });
          close();
          updateStatusUI();
          if (state.page === 'assistant') render();
        });
        wrap.querySelector('[data-act="clear"]').addEventListener('click', function () {
          LF.api.clearSettings();
          LF.toast({ type: 'info', msg: '已清除本地 DeepSeek 配置' });
          close();
          updateStatusUI();
        });
        // DeepSeek：模型动态加载 / 自定义 / 测试连接
        var sel = wrap.querySelector('#stModel');
        var custom = wrap.querySelector('#stModelCustom');
        var testBtn = wrap.querySelector('#stTest');
        var testStatus = wrap.querySelector('#stTestStatus');
        var keyInput = wrap.querySelector('#stKey');
        function readKey() { return (keyInput && keyInput.value || '').trim(); }
        function currentModel() {
          if (sel && sel.value === '__custom__') return (custom && custom.value || '').trim() || 'deepseek-flash';
          return (sel && sel.value) || 'deepseek-flash';
        }
        function fillModels(list) {
          if (!sel || !list || !list.length) return;
          var cur = currentModel();
          sel.innerHTML = list.map(function (m) {
            var id = m.id || m.model || m.name; var label = m.name || m.label || id;
            return '<option value="' + util.esc(id) + '">' + util.esc(label) + '</option>';
          }).join('') + '<option value="__custom__">自定义模型…</option>';
          var exists = false;
          for (var i = 0; i < sel.options.length; i++) if (sel.options[i].value === cur) { sel.value = cur; exists = true; break; }
          if (!exists) { sel.value = '__custom__'; if (custom) { custom.value = cur; custom.style.display = ''; } }
        }
        if (sel && custom) {
          sel.addEventListener('change', function () {
            custom.style.display = sel.value === '__custom__' ? '' : 'none';
            if (sel.value !== '__custom__') custom.value = '';
          });
        }
        // 动态模型列表（需 Key；失败回退推荐列表）
        (function loadModels() {
          if (testStatus && !readKey()) testStatus.textContent = '未配置 Key · 使用内置推荐模型列表';
          var xhr = new XMLHttpRequest();
          xhr.open('GET', '/api/deepseek/models', true);
          xhr.timeout = 12000;
          try { xhr.setRequestHeader('Accept', 'application/json'); } catch (e) { /* noop */ }
          try { if (readKey()) xhr.setRequestHeader('X-DeepSeek-Key', readKey()); } catch (e) { /* noop */ }
          xhr.onload = function () {
            var data = null; try { data = JSON.parse(xhr.responseText || 'null'); } catch (e) { data = null; }
            if (xhr.status >= 200 && xhr.status < 300 && data) {
              var d = data.data || data;
              var list = d.models || d.items || d.list || [];
              if (list && list.length) {
                fillModels(list);
                if (testStatus) testStatus.textContent = '模型列表已从本机服务加载（' + list.length + ' 个）';
                return;
              }
            }
            if (testStatus) testStatus.textContent = '未连接模型列表服务 · 使用内置推荐（' + DEFAULT_MODELS.length + ' 个）';
          };
          xhr.onerror = function () { if (testStatus) testStatus.textContent = '模型列表服务未就绪 · 使用内置推荐'; };
          xhr.ontimeout = function () { if (testStatus) testStatus.textContent = '模型列表加载超时 · 使用内置推荐'; };
          xhr.send();
        })();
        // 测试连接
        if (testBtn) testBtn.addEventListener('click', function () {
          var model = currentModel();
          var key = readKey();
          if (!key) { if (testStatus) { testStatus.textContent = '先填写 API Key（仅保存在本机浏览器）'; testStatus.className = 'ds-test-status is-warn'; } return; }
          testBtn.disabled = true; testBtn.textContent = '测试中…';
          if (testStatus) { testStatus.textContent = '正在向 ' + model + ' 发送最小请求…'; testStatus.className = 'ds-test-status'; }
          var t0 = Date.now();
          var xhr2 = new XMLHttpRequest();
          xhr2.open('POST', '/api/deepseek/test', true);
          xhr2.timeout = 30000;
          try { xhr2.setRequestHeader('Content-Type', 'application/json'); } catch (e) { /* noop */ }
          try { xhr2.setRequestHeader('X-DeepSeek-Key', key); } catch (e) { /* noop */ }
          xhr2.onload = function () {
            testBtn.disabled = false; testBtn.innerHTML = icon('play', 14) + ' 测试连接';
            var data = null; try { data = JSON.parse(xhr2.responseText || 'null'); } catch (e) { data = null; }
            var ms = Date.now() - t0;
            if (xhr2.status >= 200 && xhr2.status < 300 && data && (data.ok !== false)) {
              var d = data.data || data;
              if (testStatus) {
                testStatus.className = 'ds-test-status is-ok';
                testStatus.textContent = '连接成功 · ' + (d.model || model) + ' · ' + (d.latency_ms != null ? d.latency_ms + 'ms' : ms + 'ms') + (d.reply ? ' · “' + String(d.reply).slice(0, 24) + '…”' : '');
              }
              return;
            }
            var err = (data && (data.message || (data.error && data.error.message))) || ('HTTP ' + xhr2.status);
            if (xhr2.status === 404) err = '测试接口未就绪：本机服务需升级后可用';
            if (testStatus) { testStatus.className = 'ds-test-status is-err'; testStatus.textContent = '连接失败 · ' + err; }
          };
          xhr2.onerror = function () {
            testBtn.disabled = false; testBtn.innerHTML = icon('play', 14) + ' 测试连接';
            if (testStatus) { testStatus.className = 'ds-test-status is-err'; testStatus.textContent = '连接失败 · 无法连接本机服务'; }
          };
          xhr2.ontimeout = function () {
            testBtn.disabled = false; testBtn.innerHTML = icon('play', 14) + ' 测试连接';
            if (testStatus) { testStatus.className = 'ds-test-status is-err'; testStatus.textContent = '连接超时（30s）· 请检查 Key/网络'; }
          };
          xhr2.send(JSON.stringify({ model: model }));
        });
        // Round4 extras: brand / provider / restart / clear local
        var stBrand = wrap.querySelector('#stBrand'), stCategory = wrap.querySelector('#stCategory');
        function saveBrand() {
          try { localStorage.setItem('lf.brand.v1', JSON.stringify({ brand: (stBrand && stBrand.value || '').trim(), category: stCategory ? stCategory.value : '底妆' })); } catch (e) { /* noop */ }
        }
        if (stBrand) stBrand.addEventListener('change', saveBrand);
        if (stCategory) stCategory.addEventListener('change', saveBrand);
        wrap.querySelectorAll('[data-extra]').forEach(function (b) {
          b.addEventListener('click', function () {
            var act = b.getAttribute('data-extra');
            if (act === 'mode') {
              close();
              try {
                if (isProvider()) { if (LF.mode.exitProvider) LF.mode.exitProvider({ redirect: true }); }
                else { if (LF.mode.enterProvider) LF.mode.enterProvider({ redirect: true }); }
              } catch (e) { location.reload(); }
            }
            if (act === 'restart') {
              close();
              try { if (LF.mode.restartBrief) LF.mode.restartBrief(); } catch (e) { /* noop */ }
              location.hash = '#/survey';
            }
            if (act === 'clear') {
              if (!window.confirm('清空本地量表草稿、脚本、品牌与 DeepSeek 设置？')) return;
              try { if (LF.mode.clearAllData) LF.mode.clearAllData(); } catch (e) { /* noop */ }
              LF.api.clearSettings();
              close();
              LF.toast({ type: 'ok', msg: '本地数据已清空' });
              setTimeout(function () { location.hash = '#/survey'; location.reload(); }, 350);
            }
          });
        });
      }
    });
  };

  /* ================================================================== status UI */
  function setBadge(el, stateName, text, title) {
    if (!el) return;
    el.setAttribute('data-state', stateName);
    var txt = el.querySelector('.btxt');
    if (txt) txt.textContent = text;
    if (title) el.title = title;
  }
  function updateStatusUI() {
    var apiS = LF.api.state;
    var badgeApi = document.getElementById('badgeApi');
    var badgeAI = document.getElementById('badgeAI');
    var badgeModel = document.getElementById('badgeModel');
    if (badgeApi) {
      if (!apiS.checked) setBadge(badgeApi, 'pending', 'API 检测中');
      else if (apiS.online) setBadge(badgeApi, 'ok', 'API 已连接 · /api', '本机产品服务已连接');
      else setBadge(badgeApi, 'off', '离线数据 · 内置冻结', '未检测到本机 /api，使用内置冻结数据降级展示');
    }
    if (badgeAI) {
      if (!apiS.checked) setBadge(badgeAI, 'pending', 'DeepSeek 检测中');
      else if (apiS.online && LF.api.hasKey()) setBadge(badgeAI, 'ok', 'DeepSeek 已连接', '已在设置中配置 DeepSeek API Key');
      else if (apiS.online) setBadge(badgeAI, 'warn', 'DeepSeek 未配置 · 离线规则', '未配置 API Key：使用离线规则助手；可在右上角设置中填入自己的 Key');
      else setBadge(badgeAI, 'off', '离线模式 · 未配置 Key', '未连接本机 API：AI 助手使用离线规则模式');
    }
    if (badgeModel) { setBadge(badgeModel, 'pending', 'daoliu-quant v2.0.0-frozen', '内置冻结 skill 版本'); if (!isProvider()) badgeModel.style.display = 'none'; }
    // sidebar status
    var sys = document.getElementById('sysStatus');
    if (sys) {
      var apiDot = sys.querySelector('[data-k="api"]');
      var aiDot = sys.querySelector('[data-k="ai"]');
      var dataDot = sys.querySelector('[data-k="data"]');
      var apiVal = sys.querySelector('[data-k="apiVal"]');
      var aiVal = sys.querySelector('[data-k="aiVal"]');
      var dataVal = sys.querySelector('[data-k="dataVal"]');
      var labels = sys.querySelectorAll('.status-label');
      var customer = !isProvider();
      if (customer) {
        if (labels[0]) labels[0].textContent = '服务';
        if (labels[1]) labels[1].textContent = '网络';
        if (labels[2]) labels[2].textContent = '数据';
      }
      if (apiDot) apiDot.className = 'status-dot ' + (apiS.online ? 'on' : (apiS.checked ? 'off' : ''));
      if (apiVal) apiVal.textContent = customer ? (apiS.online ? '正常' : '离线可用') : (apiS.online ? (apiS.health && (apiS.health.version || apiS.health.skill_version) ? String(apiS.health.skill_version || apiS.health.version) : '已连接') : (apiS.checked ? '离线' : '检测中'));
      if (aiDot) aiDot.className = 'status-dot ' + (apiS.online && LF.api.hasKey() ? 'on' : (apiS.checked ? (apiS.online ? 'warn' : 'off') : ''));
      if (aiVal) aiVal.textContent = customer ? (LF.api.hasKey() ? '已连接' : '离线助手') : (apiS.online ? (LF.api.hasKey() ? '已配置 Key' : '未配置') : (apiS.checked ? '离线' : '检测中'));
      if (dataDot) dataDot.className = 'status-dot ' + (apiS.online ? 'on' : 'warn');
      if (dataVal) dataVal.textContent = customer ? (apiS.online ? '本机' : '内置示例') : (apiS.online ? '本机 API' : '内置冻结');
    }
    var footerSource = document.getElementById('footerSource');
    if (footerSource) footerSource.textContent = !isProvider() ? '本地运行 · 数据留在你的电脑' : (apiS.online ? '数据源：本机 API（/api/*）' : '数据源：内置冻结数据（离线）');
  }
  LF.updateStatusUI = updateStatusUI;

  /* ================================================================== router */
  function parseHash() {
    var h = location.hash || '';
    if (!h || h === '#' || h === '#/') return { name: 'dashboard', params: {} };
    var raw = h.replace(/^#\/?/, '');
    var qi = raw.indexOf('?');
    var path = qi >= 0 ? raw.slice(0, qi) : raw;
    var qs = qi >= 0 ? raw.slice(qi + 1) : '';
    var params = {};
    try {
      new URLSearchParams(qs).forEach(function (v, k) { params[k] = v; });
    } catch (e) { /* noop */ }
    var name = path.split('/')[0] || 'home';
    if (name === 'projects') name = 'workspace';
    if (name === 'index' || name === 'start') name = 'home';
    if (name === 'videos') name = 'workspace';
    if (name === 'analyze' || name === 'diagnostic') name = 'diagnose';
    if (name === 'chat' || name === 'ai' || name === 'help') name = 'assistant';
    if (name === 'wizard' || name === 'brief' || name === 'generate' || name === 'generate-script') name = 'survey';
    if (!PAGE_META[name]) name = 'home';
    return { name: name, params: params };
  }

  function setActiveNav(name) {
    var items = document.querySelectorAll('.nav-item[data-route]');
    for (var i = 0; i < items.length; i++) {
      var on = items[i].getAttribute('data-route') === name;
      items[i].classList.toggle('active', on);
      if (on) items[i].setAttribute('aria-current', 'page'); else items[i].removeAttribute('aria-current');
    }
  }

  function renderError(err) {
    var view = document.getElementById('view');
    if (!view) return;
    var msg = err && (err.message || err);
    var steps = (err && err.next_steps) || [];
    view.innerHTML = '<div class="page"><div class="page-head"><div><div class="kicker">ERROR</div><h1 class="page-title">页面渲染失败</h1>' +
      '<div class="page-sub">前端捕获到异常，已记录到诊断面板。可尝试刷新或切换到其他页面。</div></div></div>' +
      '<div class="errbox"><span class="err-ico">' + icon('alert', 20) + '</span><div style="flex:1">' +
      '<h3>渲染异常</h3><p class="mono" style="word-break:break-word">' + util.esc(String(msg)) + '</p>' +
      (steps.length ? '<ul class="small muted" style="margin:8px 0 0 18px">' + steps.map(function (s) { return '<li>' + util.esc(s) + '</li>'; }).join('') + '</ul>' : '') +
      '<div class="err-actions"><button class="btn btn-primary" type="button" onclick="location.reload()">刷新页面</button>' +
      '<a class="btn" href="#/dashboard">返回工作台</a></div></div></div></div>';
  }

  /* ================================================================== workspace fallback (until product-workspace module loads) */
  function workspaceFallbackHTML(params) {
    var cases = (state.data.cases || {});
    var featured = ['43', '47', '53', '31', '15'].filter(function (f) { return cases[f]; });
    var rows = featured.map(function (f, i) {
      var c = cases[f];
      var status = i < 2 ? '完成' : i === 2 ? '评分中' : '待分析';
      var cls = i < 2 ? 'done' : i === 2 ? 'running' : 'wait';
      return '<div class="pf-item ' + cls + '" data-fid="' + f + '"><span class="pf-name">' + f + '.mp4</span>' +
        '<span class="pf-meta">' + util.esc(c.class.archetype.primary + ' ' + c.class.archetype.label) + ' · DEI ' + util.num(c.dei.score, 2) + '</span>' +
        '<span class="pf-state">' + status + '</span></div>';
    }).join('');
    var tree = featured.map(function (f, i) {
      var c = cases[f];
      return '<div class="tree-item ' + (i === 0 ? 'active' : '') + '" data-tree="' + f + '"><span class="tree-ico">' + icon('analyze', 14) + '</span>' +
        '<span class="tree-name">' + f + '.mp4</span><span class="tree-badge ' + (i < 2 ? 'ok' : '') + '">' + (i < 2 ? '完成' : i === 2 ? '进行中' : '待分析') + '</span></div>';
    }).join('');
    return '<div class="page" data-page="workspace"><div class="page-head"><div><div class="kicker">PROJECTS · 项目工作区</div>' +
      '<h1 class="page-title">项目工作区 <span class="badge badge-cyan">类 DSH 项目文件夹</span> <span class="badge badge-orange" data-gloss="离线模式" title="项目模块尚未加载">演示模式</span></h1>' +
      '<div class="page-sub">以项目为单位管理商家/直播场的全部视频素材：支持拖入单文件或整个文件夹、多级目录、批量分析与逐条进度。真实上传由 product-workspace 模块 + <code class="mono">/api/projects</code> 提供。</div></div>' +
      '<div class="page-actions"><button class="btn" type="button" data-wf="new">' + icon('workspace', 15) + '新建项目</button>' +
      '<label class="btn btn-primary" for="wfFolder">' + icon('upload', 15) + '导入文件夹<input id="wfFolder" type="file" multiple webkitdirectory directory hidden></label></div></div>' +
      '<div class="projects-grid"><aside class="panel projects-tree"><div class="panel-head" style="margin-bottom:8px"><div><div class="panel-title"><span class="ico">' + icon('workspace', 15) + '</span>项目</div></div></div>' +
      '<div class="tree-project active"><span class="tree-ico">' + icon('layers', 14) + '</span><span class="tree-name">双11 底妆素材</span><span class="tree-count">5</span></div>' +
      '<div class="tree-child">' + tree + '</div>' +
      '<div class="tree-project"><span class="tree-ico">' + icon('workspace', 14) + '</span><span class="tree-name">新建项目</span></div>' +
      '<div class="chart-note" style="margin-top:10px">真实模块加载后：支持项目新建/切换、多级文件夹、右键菜单（分析/重命名/删除/定位）。</div></aside>' +
      '<section class="projects-main"><div class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico orange">' + icon('upload', 15) + '</span>导入素材</div>' +
      '<div class="panel-sub">拖入 mp4 / 整个文件夹 / 拆解信息包（video.mp4 + 文案.txt + keyframes/ + features.json）</div></div></div>' +
      '<div class="dropzone" id="wfDropzone" tabindex="0"><div class="dz-ico">' + icon('upload', 22) + '</div><b>把视频或文件夹拖到这里</b><span>支持 webkitGetAsEntry 递归目录；离线演示会列出相对路径并生成待分析条目</span></div>' +
      '<div id="wfFileList" class="wf-file-list"></div>' +
      '<div class="flex gap8" style="margin-top:10px"><button class="btn btn-primary" type="button" data-wf="analyze">' + icon('play', 14) + '开始批量分析</button>' +
      '<button class="btn" type="button" data-wf="clear">清空</button><span class="small faint" style="margin-left:auto" id="wfHint">等待导入…</span></div></div>' +
      '<div class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico blue">' + icon('activity', 15) + '</span>批量分析进度</div>' +
      '<div class="panel-sub">逐条状态：待分析 / 拆解中 / 评分中 / 完成 / 失败可重试</div></div><span class="badge badge-sm" id="wfProgressBadge">0 / ' + featured.length + ' 完成</span></div>' +
      '<div class="wf-progress"><div class="wf-bar"><span id="wfBar" style="width:40%"></span></div><span class="mono small" id="wfPct">40%</span></div>' +
      '<div class="pf-list" id="wfList">' + rows + '</div>' +
      '<div class="chart-note">演示数据来自内置 5 个精选案例；真实分析由 product-backend 队列 + skill pipeline 执行。</div></div></section></div></div>';
  }
  function bindWorkspaceFallback(view) {
    var cases = state.data.cases || {};
    var files = [];
    var listEl = view.querySelector('#wfFileList');
    var hint = view.querySelector('#wfHint');
    function renderFiles() {
      if (!listEl) return;
      listEl.innerHTML = files.slice(0, 40).map(function (f) {
        return '<div class="wf-file"><span class="tree-ico">' + icon('file', 13) + '</span><span class="wf-path">' + util.esc(f.path) + '</span><span class="wf-size mono">' + (f.size ? (f.size / 1024 / 1024).toFixed(1) + 'MB' : '') + '</span></div>';
      }).join('') + (files.length > 40 ? '<div class="chart-note">…共 ' + files.length + ' 个文件</div>' : '');
      if (hint) hint.textContent = files.length ? ('已识别 ' + files.length + ' 个文件（演示模式，不会上传）') : '等待导入…';
    }
    function addFiles(fileList) {
      Array.prototype.forEach.call(fileList || [], function (f) {
        var path = f.webkitRelativePath || f.name;
        if (files.some(function (x) { return x.path === path; })) return;
        files.push({ path: path, size: f.size, file: f });
      });
      renderFiles();
    }
    var drop = view.querySelector('#wfDropzone');
    var folderInput = view.querySelector('#wfFolder');
    if (drop) {
      drop.addEventListener('click', function () { if (folderInput) folderInput.click(); });
      drop.addEventListener('dragover', function (e) { e.preventDefault(); drop.classList.add('drag'); });
      drop.addEventListener('dragleave', function () { drop.classList.remove('drag'); });
      drop.addEventListener('drop', function (e) {
        e.preventDefault(); drop.classList.remove('drag');
        var dt = e.dataTransfer;
        if (!dt) return;
        var items = dt.items;
        if (items && items.length && items[0].webkitGetAsEntry) {
          var entries = [];
          Array.prototype.forEach.call(items, function (it) { var en = it.webkitGetAsEntry && it.webkitGetAsEntry(); if (en) entries.push(en); });
          var pending = 0;
          function walk(entry, prefix) {
            if (entry.isFile) {
              pending++;
              entry.file(function (f) {
                var path = prefix + f.name;
                if (!files.some(function (x) { return x.path === path; })) files.push({ path: path, size: f.size, file: f });
                pending--;
                if (pending === 0) renderFiles();
              }, function () { pending--; });
            } else if (entry.isDirectory) {
              var reader = entry.createReader();
              pending++;
              reader.readEntries(function (ents) {
                Array.prototype.forEach.call(ents, function (en) { walk(en, prefix + entry.name + '/'); });
                pending--;
                if (pending === 0) renderFiles();
              }, function () { pending--; });
            }
          }
          entries.forEach(function (en) { walk(en, ''); });
          setTimeout(renderFiles, 300);
        } else if (dt.files) addFiles(dt.files);
      });
    }
    if (folderInput) folderInput.addEventListener('change', function () { addFiles(folderInput.files); });
    // batch analysis demo
    var list = view.querySelector('#wfList');
    var bar = view.querySelector('#wfBar');
    var pct = view.querySelector('#wfPct');
    var badge = view.querySelector('#wfProgressBadge');
    var running = false;
    function startAnalyze() {
      if (running) return;
      running = true;
      var fids = ['43', '47', '53', '31', '15'];
      var i = 0;
      var states = fids.map(function () { return '待分析'; });
      function step() {
        if (i >= fids.length) { running = false; if (hint) hint.textContent = '演示批量分析完成（真实队列由后端 /api/jobs 提供）'; return; }
        states[i] = '拆解中';
        paint(); i++;
        setTimeout(function () {
          states[i - 1] = '评分中'; paint();
          setTimeout(function () {
            states[i - 1] = '完成'; paint(); step();
          }, 620);
        }, 520);
      }
      step();
    }
    function paint() {
      var fids = ['43', '47', '53', '31', '15'];
      var done = 0;
      if (list) list.innerHTML = fids.map(function (f, i) {
        var st = statesState[f];
        return '<div class="pf-item ' + st.cls + '"><span class="pf-name">' + f + '.mp4</span><span class="pf-meta">' + util.esc((cases[f] ? cases[f].class.archetype.primary + ' ' + cases[f].class.archetype.label : '')) + '</span><span class="pf-state">' + st.text + '</span>' +
          (st.retry ? '<button class="btn btn-sm" type="button" data-retry="' + f + '">重试</button>' : '') + '</div>';
        if (st.text === '完成') done++;
      }).join('');
      var p = Math.round(done / fids.length * 100);
      if (bar) bar.style.width = p + '%';
      if (pct) pct.textContent = p + '%';
      if (badge) badge.textContent = done + ' / ' + fids.length + ' 完成';
      if (list) list.querySelectorAll('[data-retry]').forEach(function (b) { b.addEventListener('click', function () { statesState[b.getAttribute('data-retry')] = { text: '完成', cls: 'done' }; paint(); }); });
    }
    var statesState = { '43': { text: '完成', cls: 'done' }, '47': { text: '完成', cls: 'done' }, '53': { text: '评分中', cls: 'running' }, '31': { text: '待分析', cls: 'wait' }, '15': { text: '待分析', cls: 'wait' } };
    view.querySelectorAll('[data-wf]').forEach(function (b) {
      b.addEventListener('click', function () {
        var act = b.getAttribute('data-wf');
        if (act === 'analyze') { LF.toast({ type: 'info', title: '演示批量分析', msg: '真实队列需要 product-workspace 模块与 /api/jobs；这里演示逐条状态变化' }); startAnalyze(); }
        if (act === 'clear') { files = []; renderFiles(); }
        if (act === 'new') LF.toast({ type: 'info', title: '新建项目', msg: '真实功能由 product-workspace 模块提供（/api/projects）' });
      });
    });
    view.querySelectorAll('[data-tree]').forEach(function (t) {
      t.addEventListener('click', function () {
        view.querySelectorAll('[data-tree]').forEach(function (x) { x.classList.toggle('active', x === t); });
        var fid = t.getAttribute('data-tree');
        var c = cases[fid];
        if (c) LF.drawer.open({ title: '项目文件 · ' + fid + '.mp4', body: '<div class="kv"><div class="kv-row"><span class="k">项目</span><span class="v">双11 底妆素材</span></div>' +
          '<div class="kv-row"><span class="k">路径</span><span class="v">videos/' + fid + '/视频.mp4</span></div>' +
          '<div class="kv-row"><span class="k">内容形态</span><span class="v">' + util.esc(c.class.archetype.primary + ' ' + c.class.archetype.label) + '</span></div>' +
          '<div class="kv-row"><span class="k">DEI</span><span class="v">' + util.num(c.dei.score, 2) + ' / ' + util.esc(c.dei.tier) + '</span></div></div>' +
          '<div class="note" style="margin-top:12px">演示模式：真实项目文件树/分析结果由 product-workspace 模块接管，并触发 L1–L6 结果工作区。</div>',
          foot: '<button class="btn" type="button" data-close="1">关闭</button><button class="btn btn-primary" type="button" data-open-analysis>在分析页打开</button>',
          onMount: function (d, close) { var b = d.querySelector('[data-open-analysis]'); if (b) b.addEventListener('click', function () { close(); location.hash = '#/analyze?sample=' + fid; }); } });
      });
    });
  }

  function render() {
    var view = document.getElementById('view');
    if (!view) return;
    var r = parseHash();
    // Round4: mode guard / first-run gate / route resolution
    if (LF.mode && typeof LF.mode.guardRoute === 'function') {
      try {
        var g = LF.mode.guardRoute(r.name, r.params);
        if (g) {
          if (g.redirectTo) { location.replace(g.redirectTo); return; }
          if (g.notice && typeof LF.mode.notify === 'function') LF.mode.notify(g.notice);
          if (g.route) r.name = g.route;
          state.mode = g.mode || (isProvider() ? 'provider' : 'customer');
        }
      } catch (e) { state.errors.push('guard: ' + (e && e.message)); }
    }
    state.page = r.name;
    state.params = r.params;
    var meta = pageMetaFor(r.name);
    var crumb = document.getElementById('crumbPage');
    if (crumb) crumb.textContent = meta.title;
    var topTitle = document.getElementById('topbarTitle');
    if (topTitle) topTitle.textContent = meta.title;
    document.title = meta.title + ' · LIVEFLOW Quant Studio';
    document.documentElement.setAttribute('data-lf-page', r.name);
    setActiveNav(r.name);
    closeMobileNav();
    // update page if module exists
    var page = LF.pages[r.name];
    if (r.name === 'workspace' && !(page && typeof page.render === 'function')) {
      try {
        view.innerHTML = workspaceFallbackHTML(r.params);
        bindWorkspaceFallback(view, r.params);
        view.scrollTop = 0;
        try { if (LF.interactions && LF.interactions.initMotion) LF.interactions.initMotion(view); } catch (e) { /* noop */ }
      } catch (e) {
        state.errors.push('workspace fallback: ' + (e && e.message));
        pushDiag();
        view.innerHTML = '<div class="page"><div class="page-head"><div><div class="kicker">PROJECTS</div><h1 class="page-title">项目工作区</h1>' +
          '<div class="page-sub">项目工作区模块加载中：product-workspace 的 <code class="mono">js/features/workspace.js</code> 尚未就绪。</div></div></div>' +
          '<div class="errbox"><span class="err-ico">' + icon('alert', 20) + '</span><div><h3>模块占位</h3><p class="mono">' + util.esc(e && e.message) + '</p>' +
          '<div class="err-actions"><a class="btn btn-primary" href="#/analyze?sample=43">先看视频分析</a><a class="btn" href="#/dashboard">返回工作台</a></div></div></div></div>';
      }
      applyModeShell();
      return;
    }
    if (!page || typeof page.render !== 'function') {
      if (!isProvider()) { location.replace('#/home'); return; }
      renderError(new Error('页面模块未注册：' + r.name));
      return;
    }
    try {
      view.innerHTML = '';
      page.render({ el: view, params: r.params, data: state.data, state: state, meta: meta });
      view.scrollTop = 0;
      try { if (LF.interactions) { LF.interactions.initMotion(view); LF.interactions.lazyCharts(); } } catch (e) { /* noop */ }
      requestAnimationFrame(function () { try { LF.charts.redrawAll(); } catch (e) { /* noop */ } });
      applyModeShell();
    } catch (e) {
      state.errors.push(String(e && e.stack || e));
      renderError(e);
      pushDiag();
      applyModeShell();
    }
  }
  LF.render = render;
  LF.navigate = function (hash) {
    if (location.hash === hash) { render(); return; }
    location.hash = hash;
  };

  /* ================================================================== nav / shell events */
  function closeMobileNav() {
    var sb = document.getElementById('sidebar');
    var btn = document.getElementById('menuBtn');
    if (sb) sb.classList.remove('open');
    if (btn) btn.setAttribute('aria-expanded', 'false');
  }
  function bindShell() {
    // inject icons
    var nodes = document.querySelectorAll('[data-icon]');
    for (var i = 0; i < nodes.length; i++) {
      var nm = nodes[i].getAttribute('data-icon');
      nodes[i].innerHTML = icon(nm, nm === 'menu' || nm === 'settings' || nm === 'help' ? 18 : 18);
    }
    document.addEventListener('click', function (e) {
      var t = e.target;
      if (!t || !t.closest) return;
      var actionEl = t.closest('[data-action]');
      if (actionEl) {
        var act = actionEl.getAttribute('data-action');
        if (act === 'settings') { e.preventDefault(); LF.openSettings(); }
        if (act === 'reload-api') { e.preventDefault(); refreshApi(true); }
      }
    });
    var menuBtn = document.getElementById('menuBtn');
    if (menuBtn) menuBtn.addEventListener('click', function () {
      var sb = document.getElementById('sidebar');
      var open = sb.classList.toggle('open');
      menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    // click outside to close mobile nav
    document.addEventListener('click', function (e) {
      var sb = document.getElementById('sidebar');
      if (!sb || !sb.classList.contains('open')) return;
      if (e.target.closest('#sidebar') || e.target.closest('#menuBtn')) return;
      closeMobileNav();
    });
    window.addEventListener('hashchange', render);
    // shortcut: g then d etc. (simple alt+1..6)
    document.addEventListener('keydown', function (e) {
      if (e.altKey && /^[1-6]$/.test(e.key)) {
        var names = ['dashboard', 'analyze', 'cases', 'model', 'assistant', 'skill'];
        e.preventDefault();
        location.hash = '#/' + names[Number(e.key) - 1];
      }
    });
    document.addEventListener('lf:status', function () { updateStatusUI(); });
    // product-workspace result hand-off → render into the L1–L6 result workspace
    document.addEventListener('lf:workspace:result', function (e) {
      var detail = e && e.detail;
      if (!detail || !detail.analysis) return;
      state.workspaceAnalysis = detail.analysis;
      state.workspaceProject = detail.project || null;
      LF.state.workspaceAnalysis = detail.analysis;
      if (LF.pages.analyze && typeof LF.pages.analyze.render === 'function') {
        if (parseHash().name === 'analyze') render();
        else location.hash = '#/analyze';
      }
    });
    document.addEventListener('lf:workspace:open', function (e) {
      var d = e && e.detail;
      if (d && d.route) location.hash = d.route;
    });
  }

  /* ================================================================== diagnostics */
  function pushDiag() {
    var d = document.getElementById('lf-diag');
    var payload = {
      page: state.page,
      errors: state.errors,
      online: LF.api.state.online,
      source: LF.api.state.source,
      time: util.now()
    };
    if (d) d.textContent = JSON.stringify(payload);
    document.documentElement.setAttribute('data-lf-errors', String(state.errors.length));
  }
  function installNetAudit() {
    if (window.__LF_NET_AUDIT__) return;
    window.__LF_NET_AUDIT__ = { fails: [] };
    var origOpen = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function (method, url) {
      this.__lf_url = String(url || '');
      return origOpen.apply(this, arguments);
    };
    var origSend = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.send = function () {
      var xhr = this;
      xhr.addEventListener('loadend', function () {
        try {
          if (xhr.status >= 400 && xhr.__lf_url) {
            var rec = { status: xhr.status, url: xhr.__lf_url, method: xhr.__lf_method || '' };
            window.__LF_NET_AUDIT__.fails.push(rec);
            if (window.__LF_NET_AUDIT__.fails.length > 20) window.__LF_NET_AUDIT__.fails.shift();
            document.documentElement.setAttribute('data-lf-net-fails', JSON.stringify(window.__LF_NET_AUDIT__.fails));
          }
        } catch (e) { /* noop */ }
      });
      return origSend.apply(this, arguments);
    };
  }

  function installDiagnostics() {
    window.addEventListener('error', function (e) {
      var msg = (e && e.message) || 'unknown error';
      if (String(msg).indexOf('ResizeObserver') >= 0) return;
      state.errors.push(msg + (e && e.filename ? ' @ ' + e.filename + ':' + e.lineno : ''));
      pushDiag();
    });
    window.addEventListener('unhandledrejection', function (e) {
      var r = e && e.reason;
      var msg = (r && (r.message || r.code)) || String(r || 'unhandled promise rejection');
      state.errors.push('Promise: ' + msg);
      pushDiag();
    });
    pushDiag();
  }

  /* ================================================================== data / boot */
  function mergeFallback() {
    var fb = (LF.api.fallback && LF.api.fallback()) || {};
    state.data = {
      samples: fb.samples || [],
      model: fb.model || {},
      skill: fb.skill || {},
      workbench: fb.workbench || {},
      meta: fb.meta || {},
      frozen: fb.frozen_metrics || {},
      cases: fb.cases || {}
    };
    LF.data = state.data;
  }

  function refreshApi(notify) {
    var btnToast = notify ? LF.toast({ type: 'info', title: '正在重连本机 API…', msg: '探测 /api/health 并重新加载数据', timeout: 2000 }) : null;
    return LF.api.health().then(function () {
      return LF.api.loadAll().then(function (d) {
        state.data = d;
        LF.data = d;
        updateStatusUI();
        render();
        if (notify) LF.toast({ type: 'ok', title: 'API 已连接', msg: '已切换为后端数据源（' + d.samples.length + ' 条样本）' });
      });
    }).catch(function (err) {
      state.data = state.data || {};
      mergeFallback();
      updateStatusUI();
      render();
      if (notify) LF.toast({ type: 'warn', title: '未连接本机 API', msg: '继续使用内置冻结数据（离线数据）。' + (err && err.next_steps && err.next_steps[0] ? ' ' + err.next_steps[0] : '') });
    });
  }
  LF.refreshApi = refreshApi;

  function installUnhandledGuard() {
    if (window.__LF_UNHANDLED_INSTALLED__) return;
    window.__LF_UNHANDLED_INSTALLED__ = true;
    window.__LF_UNHANDLED__ = [];
    window.addEventListener('unhandledrejection', function (ev) {
      try {
        var r = ev && ev.reason;
        var msg = (r && (r.message || r.code || String(r))) || 'unknown rejection';
        var rec = { message: String(msg).slice(0, 300), time: new Date().toISOString(), stack: (r && r.stack ? String(r.stack).slice(0, 500) : '') };
        window.__LF_UNHANDLED__.push(rec);
        if (window.__LF_UNHANDLED__.length > 10) window.__LF_UNHANDLED__.shift();
        try { state.errors.push('unhandled: ' + rec.message); pushDiag(); } catch (e2) { /* noop */ }
        document.documentElement.setAttribute('data-lf-unhandled', String(window.__LF_UNHANDLED__.length));
      } catch (e) { /* noop */ }
      // 作为产品安全网：避免用户可见控制台噪音；证据仍保存在 __LF_UNHANDLED__ / 诊断面板
      if (ev && typeof ev.preventDefault === 'function') ev.preventDefault();
    });
  }

  function boot() {
    installDiagnostics();
    try { installUnhandledGuard(); } catch (e) { /* noop */ }
    try { installNetAudit(); } catch (e) { /* noop */ }
    mergeFallback();
    bindShell();
    try { if (LF.interactions) LF.interactions.init(); } catch (e) { /* noop */ }
    // Round4: mode.js init (idempotent) → seed demo state → theme → render
    var seeded = {};
    try {
      if (LF.mode && LF.mode.init) LF.mode.init();
    } catch (e) { state.errors.push('mode init: ' + (e && e.message)); }
    try { seeded = seedFromUrl(); } catch (e) { seeded = {}; }
    // ?demo=1: 自动生成 demo script（绕过首启门，供演示/截图；真实流程仍需量表）
    try {
      var dq = new URLSearchParams(location.search).get('demo');
      if (dq === '1' && LF.script && (!localStorage.getItem('lf.script.current.v1') || !JSON.parse(localStorage.getItem('lf.script.current.v1') || 'null'))) {
        var demoBrief = customerDemoBrief();
        var demoScript = LF.script.generate(demoBrief, { duration: 30 });
        demoScript.__brief = demoBrief;
        localStorage.setItem('lf.script.current.v1', JSON.stringify(demoScript));
      }
    } catch (e) { state.errors.push('demo seed: ' + (e && e.message)); }
    syncThemeFromMode();
    updateStatusUI();
    // normalise empty hash
    if (!location.hash) {
      var def = isProvider() ? '#/dashboard' : '#/home';
      try { history.replaceState(null, '', def); } catch (e) { location.hash = def; }
    }
    render();
    try { installFontGuard(); } catch (e) { /* noop */ }
    try { if (LF.interactions) LF.interactions.initMotion(document); } catch (e) { /* noop */ }
    if (seeded.open === 'settings') setTimeout(function () { try { LF.openSettings(); } catch (e) { /* noop */ } }, 320);
    state.booting = false;
    // probe API (async — fallback already rendered)
    LF.api.health().then(function () {
      return LF.api.loadAll().then(function (d) {
        state.data = d;
        LF.data = d;
        state.apiTried = true;
        updateStatusUI();
        render();
      });
    }).catch(function () {
      state.apiTried = true;
      updateStatusUI();
      render();
    });
    // expose ready flag for headless checks
    setTimeout(function () { window.__LF_READY__ = true; }, 400);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
