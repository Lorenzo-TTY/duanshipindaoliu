/* =============================================================================
   LIVEFLOW Quant Studio · features/mode.js — 客户 / 服务商双模式 IA 控制模块
   -----------------------------------------------------------------------------
   职责（客户黑箱 + 首启门）：
     1) 模式：isCustomer / isProvider / enterProvider / exitProvider
        - provider 仅由 URL `?provider=1` 或 `#/provider` 开启；仅存 sessionStorage
     2) 路由守卫：guardRoute(route) -> {allow, redirect, notice, ...}
        - 客户模式直访内部页（cases/model/skill/dashboard/audit/trace）→ 首页 + 提示
        - 首启门：无有效 brief → 强制量表向导（#/survey）
     3) 首启门：firstRunGate() / getBriefStatus() / getBrief / saveDraft /
        completeBrief / restartBrief / clearAllData
        - localStorage `lf_brief_v1`（完成）/ `lf_survey_draft_v1`（草稿）
     4) 壳层清理：applyShell() 隐藏内部导航/入口、清洗导航/页脚内部词、
        provider 徽标与退出；维护 html[data-lf-mode|data-lf-theme|data-lf-brief-status]
     5) 自检：auditCustomerCopy() / probe()
   集成：index.html 在 app.js 之前加载本文件；app.js 见 INTEGRATION.md（≤10 行）。
   约定：零依赖、ES5、IIFE、window.LF.mode 唯一实现（window.LFMode 为兼容别名）。
   ========================================================================== */
(function (global) {
  'use strict';

  var LF = (global.LF = global.LF || {});
  if (LF.mode && LF.mode.__lfMode) return; // 幂等：不覆盖已加载实现

  var VERSION = '2.0.0';

  /* ------------------------------------------------------------------ config */
  var CONFIG = {
    /* storage */
    briefKey: 'lf_brief_v1',
    draftKey: 'lf_survey_draft_v1',
    prevKey: 'lf_brief_prev_v1',
    deferKey: 'lf_gate_defer_v1',
    providerKey: 'lf_provider_v1',
    deepseekKey: 'lf.deepseek.settings.v1',
    clearKeyPrefixes: ['lf.', 'lf_'],

    /* routes */
    customerHome: '#/home',
    providerHome: '#/dashboard',
    gateRoute: '#/survey',
    providerParam: 'provider',
    gateExemptRoutes: ['survey', 'settings'],

    /* theme */
    customerTheme: 'light',
    providerTheme: 'dark',

    /* backend double-write（可选，失败静默） */
    briefEndpoint: '', /* v3：客户本地优先；后端 brief 契约不同，避免 400 噪音 */
    briefEndpointFallbacks: ['/api/survey/save'],

    /* 自动保护：app.js 未接入也生效（内部路由守卫/链接拦截/壳层清理） */
    autoGuard: true,
    autoInit: true,
    /* 客户模式对页面内容做 Tier-1 内部词兜底清洗（页面 owner 仍负责正确文案） */
    scrubPageCopy: true,
    /* 首启门自动重定向：'auto' 时仅在 survey 页面已就绪时启用；
       frontend 也可 init({surveyReady:true}) 或 html[data-lf-survey-ready] 强制开启 */
    autoFirstRun: false,
    surveyReady: null
  };

  /* 客户可见导航（顺序固定；内部项绝不出现） */
  var NAV = [
    { route: 'home', hash: '#/home', label: '首页', icon: 'dashboard' },
    { route: 'survey', hash: '#/survey', label: '量表填写', icon: 'edit' },
    { route: 'workspace', hash: '#/workspace', label: '我的视频', icon: 'workspace' },
    { route: 'diagnose', hash: '#/diagnose', label: '视频诊断', icon: 'analyze' },
    { route: 'assistant', hash: '#/assistant', label: '帮我看看', icon: 'assistant' }
  ];

  /* 内部页（客户模式一律阻断） */
  var INTERNAL_ROUTES = ['dashboard', 'cases', 'model', 'skill', 'audit', 'trace'];

  var PROVIDER_NAV = [
    { route: 'dashboard', hash: '#/dashboard', label: '工作台', icon: 'dashboard' },
    { route: 'cases', hash: '#/cases', label: '案例库', icon: 'cases' },
    { route: 'model', hash: '#/model', label: '模型与口径', icon: 'model' },
    { route: 'skill', hash: '#/skill', label: '技能与评测', icon: 'skill' },
    { route: 'audit', hash: '#/audit', label: '数据审计', icon: 'shield' },
    { route: 'trace', hash: '#/trace', label: '工具轨迹', icon: 'tool' }
  ];

  /* 规范名 = 前端 PAGE_META / LF.pages 使用的名称；别名仅做兼容重定向 */
  var CUSTOMER_ROUTES = ['home', 'survey', 'script', 'workspace', 'diagnose', 'video', 'assistant', 'settings'];
  var ROUTE_ALIASES = {
    '': 'home', index: 'home', start: 'home', landing: 'home', welcome: 'home',
    brief: 'survey', wizard: 'survey', generate: 'survey',
    scripts: 'script',
    'my-videos': 'workspace', videos: 'workspace', projects: 'workspace',
    analyze: 'diagnose', diagnostic: 'diagnose', 'video-diagnose': 'diagnose',
    chat: 'assistant', ai: 'assistant', help: 'assistant',
    config: 'settings', preferences: 'settings', preference: 'settings',
    samples: 'cases', models: 'model', skills: 'skill',
    'data-audit': 'audit', 'tool-trace': 'trace'
  };

  var NOTICE_PROVIDER_ONLY = '该功能仅服务商可用';

  /* 壳层内部词清洗（客户模式；provider 模式恢复原文） */
  var SCRUB_ROOTS = ['#sidebar', 'header.topbar', '.topbar', 'footer', '.footer', '.brand-sub', '#crumb', '#sysStatus', '.sidebar-note'];
  /* 页面内容兜底清洗（页面 owner 仍负责文案；mode.js 只清 Tier-1 内部词，防客户区泄漏） */
  var SCRUB_PAGE_ROOTS = ['#view', 'main#view'];
  var SCRUB_REPLACEMENTS = [
    [/daoliu-quant[^\s·,;，。；]*/gi, ''],
    [/v2\.0\.0-frozen/gi, ''],
    [/model_spec[^\s·,;，。；]*/gi, ''],
    [/内置冻结数据/g, '离线数据'],
    [/内置冻结/g, '离线'],
    [/冻结模型/g, ''],
    [/量化工作台/g, '短视频助手'],
    [/模型与口径/g, '评估说明'],
    [/模型口径/g, '评估说明'],
    [/技能与评测/g, '评估说明'],
    [/技能评测/g, '评估说明'],
    [/案例库/g, '参考素材'],
    [/数据审计/g, '数据说明'],
    [/工具轨迹/g, '执行记录'],
    [/内置\s*skill/gi, ''],
    [/\bskill\b/gi, ''],
    [/冻结数据/g, '内置数据'],
    [/冻结指标/g, '内置指标'],
    [/冻结/g, '固定'],
    [/解释模型口径/g, '解释评估依据'],
    [/解释模型/g, '解释评估依据'],
    [/服务商模式/g, '']
  ];
  /* 客户模式需要隐藏的遗留内部元素（Round3 壳层） */
  var LEGACY_HIDE = [
    '#badgeModel',
    'a[href="#/skill"]',
    'a[href="#/cases"]',
    'a[href="#/model"]',
    'a[href="#/dashboard"]',
    '[data-action="reload-api"]'
  ];
  /* 文案扫描：Tier-1（FAIL）/ Tier-2（WARN，允许设置上下文豁免） */
  var TIER1 = /案例库|模型与口径|模型口径|量化模型|内置模型|模型迭代|技能与评测|技能评测|数据审计|工具轨迹|daoliu-quant|model_spec|v2\.0\.0-frozen|内置冻结|冻结模型|\bskill\b/gi;
  var TIER2 = /\b模型\b|权重矩阵|阈值|I[1-9]|DEI/g;

  /* --------------------------------------------------------------- utilities */
  function isOn(v) { return v === '1' || v === 'true' || v === 'on' || v === 'yes' || v === true; }
  function isOff(v) { return v === '0' || v === 'false' || v === 'off' || v === 'no' || v === false; }
  function qsa(root, sel) {
    try { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
    catch (e) { return []; }
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function lsGet(key) { try { return global.localStorage.getItem(key); } catch (e) { return null; } }
  function lsSet(key, val) { try { global.localStorage.setItem(key, val); return true; } catch (e) { return false; } }
  function lsDel(key) { try { global.localStorage.removeItem(key); return true; } catch (e) { return false; } }
  function ssGet(key) { try { return global.sessionStorage.getItem(key); } catch (e) { return null; } }
  function ssSet(key, val) { try { global.sessionStorage.setItem(key, val); return true; } catch (e) { return false; } }
  function ssDel(key) { try { global.sessionStorage.removeItem(key); return true; } catch (e) { return false; } }
  function parseJson(raw) { if (!raw) return null; try { return JSON.parse(raw); } catch (e) { return null; } }
  function isNonEmptyContainer(v) {
    if (!v) return false;
    if (Array.isArray(v)) return v.length > 0;
    if (typeof v === 'object') {
      for (var k in v) { if (Object.prototype.hasOwnProperty.call(v, k)) { return true; } }
    }
    return false;
  }
  function dispatch(name, detail) {
    try {
      var ev;
      if (typeof global.CustomEvent === 'function') ev = new global.CustomEvent(name, { detail: detail || {} });
      else { ev = document.createEvent('CustomEvent'); ev.initCustomEvent(name, false, false, detail || {}); }
      document.dispatchEvent(ev);
    } catch (e) { /* noop */ }
  }
  function cleanRouteName(name) {
    var s = String(name == null ? '' : name).trim().toLowerCase();
    s = s.replace(/^#/, '').replace(/^\/+/, '');
    var q = s.indexOf('?'); if (q >= 0) s = s.slice(0, q);
    var h = s.indexOf('#'); if (h >= 0) s = s.slice(0, h);
    return (s.split('/')[0] || '').replace(/[^a-z0-9_-]/g, '');
  }
  function hashRoute() {
    var h = (global.location && global.location.hash) || '';
    return cleanRouteName(h) || '';
  }
  function queryParam(name) {
    try {
      if (global.location && typeof global.URLSearchParams === 'function') {
        return new global.URLSearchParams(global.location.search || '').get(name);
      }
      var m = new RegExp('[?&]' + name + '=([^&]*)').exec((global.location && global.location.search) || '');
      return m ? decodeURIComponent(m[1]) : null;
    } catch (e) { return null; }
  }
  function sameHash(a, b) {
    if (!a || !b) return false;
    return String(a).replace(/^#?\/?/, '') === String(b).replace(/^#?\/?/, '');
  }
  function go(hash) {
    if (!hash) return;
    try {
      if (sameHash((global.location.hash || ''), hash)) return;
      if (global.history && global.history.replaceState) {
        global.history.replaceState(null, '', hash);
        /* replaceState 不触发 hashchange：手动派发一次，保证 SPA 渲染 */
        try { global.dispatchEvent(new global.Event('hashchange')); } catch (e) { location.hash = hash; }
      } else {
        global.location.hash = hash;
      }
    } catch (e) {
      try { global.location.hash = hash; } catch (e2) { /* noop */ }
    }
  }

  /* ------------------------------------------------------------------- mode */
  var providerParsed = false;
  function bootstrapProviderFlag() {
    if (providerParsed) return;
    providerParsed = true;
    try {
      var q = queryParam(CONFIG.providerParam);
      if (isOn(q)) ssSet(CONFIG.providerKey, '1');
      else if (isOff(q)) { ssDel(CONFIG.providerKey); stripProviderParam(); }
      else if (hashRoute() === 'provider') ssSet(CONFIG.providerKey, '1');
    } catch (e) { /* noop */ }
  }
  function stripProviderParam() {
    try {
      if (!global.history || !global.history.replaceState || !global.location.search) return;
      var url = new global.URLSearchParams(global.location.search);
      url.delete(CONFIG.providerParam);
      var qs = url.toString();
      var next = global.location.pathname + (qs ? '?' + qs : '') + (global.location.hash || '');
      global.history.replaceState(null, '', next);
    } catch (e) { /* noop */ }
  }
  function isProvider() {
    bootstrapProviderFlag();
    return ssGet(CONFIG.providerKey) === '1';
  }
  function isCustomer() { return !isProvider(); }
  function setProvider(on) { if (on) ssSet(CONFIG.providerKey, '1'); else ssDel(CONFIG.providerKey); }
  function applyModeState() {
    var provider = isProvider();
    if (document.documentElement) {
      document.documentElement.setAttribute('data-lf-mode', provider ? 'provider' : 'customer');
      document.documentElement.setAttribute('data-lf-theme', provider ? CONFIG.providerTheme : CONFIG.customerTheme);
      document.documentElement.setAttribute('data-lf-brief-status', getBriefStatus());
    }
    if (document.body) {
      if (document.body.classList) {
        document.body.classList.toggle('provider-theme', provider);
        document.body.classList.toggle('lf-customer', !provider);
      }
    }
    return provider;
  }

  /* ----------------------------------------------------------------- themes */
  /* 客户浅色 + provider 深色分别维护主题标记：
     - customer: html[data-lf-theme="light"], body.lf-customer
     - provider: html[data-lf-theme="dark"], body.provider-theme（beauty-ui tokens 深色） */

  /* ------------------------------------------------------------------ style */
  var STYLE_ID = 'lf-mode-style';
  function ensureStyle() {
    if (!document.head && !document.documentElement) return;
    if (document.getElementById(STYLE_ID)) return;
    var css =
      '[data-lf-hidden]{display:none!important}' +
      '.lf-provider-badge{position:fixed;right:16px;bottom:16px;z-index:2147483000;display:flex;align-items:center;gap:8px;' +
      'padding:8px 12px;border-radius:999px;background:rgba(20,26,44,.92);color:#F4F1FF;font:12px/1.4 "Microsoft YaHei",system-ui,sans-serif;' +
      'box-shadow:0 6px 24px rgba(0,0,0,.28);border:1px solid rgba(255,255,255,.18);backdrop-filter:blur(6px)}' +
      '.lf-provider-badge b{font-weight:600;letter-spacing:.04em}' +
      '.lf-provider-badge button{cursor:pointer;border:1px solid rgba(255,255,255,.35);background:transparent;color:inherit;' +
      'border-radius:999px;padding:2px 10px;font-size:12px;line-height:1.6}' +
      '.lf-provider-badge button:hover{background:rgba(255,255,255,.14)}' +
      '#lf-mode-banner{position:fixed;left:50%;bottom:28px;transform:translateX(-50%);z-index:2147483000;max-width:min(560px,92vw);' +
      'padding:10px 16px;border-radius:12px;background:#3E2B33;color:#FFF6F1;font:14px/1.5 "Microsoft YaHei",system-ui,sans-serif;' +
      'box-shadow:0 10px 30px rgba(62,43,51,.28)}';
    var style = document.createElement('style');
    style.id = STYLE_ID;
    style.appendChild(document.createTextNode(css));
    (document.head || document.documentElement).appendChild(style);
  }

  /* ------------------------------------------------------------------ shell */
  var scrubApplied = false;
  var scrubRegistry = [];
  var scrubHiddenEls = [];
  var scrubbedNodes = (typeof WeakSet === 'function') ? new WeakSet() : null;
  var shellHidden = [];   /* {el, prevAttr} */
  var providerBadge = null;
  var listenersInstalled = false;
  var initDone = false;

  function setElHidden(el, hide, track) {
    if (!el || !el.setAttribute) return;
    if (hide) {
      if (el.getAttribute('data-lf-hidden') !== '1') {
        el.setAttribute('data-lf-hidden', '1');
        if (track !== false) shellHidden.push(el);
      }
    } else {
      el.removeAttribute('data-lf-hidden');
    }
  }
  function hideLegacy(provider) {
    for (var i = 0; i < LEGACY_HIDE.length; i++) {
      var els = qsa(document, LEGACY_HIDE[i]);
      for (var j = 0; j < els.length; j++) setElHidden(els[j], !provider);
    }
  }
  function applyNavVisibility(provider) {
    var items = qsa(document, '.nav-item[data-route]');
    for (var i = 0; i < items.length; i++) {
      var route = cleanRouteName(items[i].getAttribute('data-route'));
      if (isInternalRoute(route)) setElHidden(items[i], !provider);
    }
    var providerOnly = qsa(document, '[data-provider-only], [data-mode="provider"]');
    for (var k = 0; k < providerOnly.length; k++) setElHidden(providerOnly[k], !provider);
  }
  function applyRepl(s, repl) {
    var list = repl || SCRUB_REPLACEMENTS;
    var next = s;
    for (var i = 0; i < list.length; i++) next = next.replace(list[i][0], list[i][1]);
    next = next.replace(/[ \t]{2,}/g, ' ').replace(/·\s*·/g, '·');
    return next;
  }
  function scrubTextNodes(root, repl) {
    var walker;
    try {
      walker = document.createTreeWalker(root, 4 /* NodeFilter.SHOW_TEXT */, null, false);
    } catch (e) { return; }
    var node = walker.nextNode();
    while (node) {
      var orig = node.nodeValue;
      var next = applyRepl(orig, repl);
      if (next !== orig) {
        /* 首次出现（或 app 重新渲染出的新内部词）→ 记录原文用于 provider 恢复 */
        if (!scrubbedNodes || !scrubbedNodes.has(node)) {
          scrubRegistry.push({ type: 'text', node: node, orig: orig });
          if (scrubbedNodes) scrubbedNodes.add(node);
        }
        node.nodeValue = next;
      }
      node = walker.nextNode();
    }
  }
  function scrubPageCopy() {
    if (CONFIG.scrubPageCopy === false) return;
    for (var i = 0; i < SCRUB_PAGE_ROOTS.length; i++) {
      var roots = qsa(document, SCRUB_PAGE_ROOTS[i]);
      for (var j = 0; j < roots.length; j++) scrubTextNodes(roots[j], SCRUB_REPLACEMENTS);
    }
  }
  function scrubAttrs(root) {
    var attrs = ['title', 'aria-label', 'placeholder', 'alt'];
    var els = qsa(root, '[title],[aria-label],[placeholder],[alt]');
    for (var i = 0; i < els.length; i++) {
      for (var a = 0; a < attrs.length; a++) {
        var v = els[i].getAttribute(attrs[a]);
        if (!v) continue;
        var next = v;
        for (var r = 0; r < SCRUB_REPLACEMENTS.length; r++) next = next.replace(SCRUB_REPLACEMENTS[r][0], SCRUB_REPLACEMENTS[r][1]);
        if (next !== v) {
          scrubRegistry.push({ type: 'attr', el: els[i], name: attrs[a], orig: v });
          els[i].setAttribute(attrs[a], next);
        }
      }
    }
  }
  function hideEmptySeparators() {
    var seps = qsa(document, '.footer .footer-sep, footer .footer-sep, .footer-left > span, .footer-right > span');
    for (var i = 0; i < seps.length; i++) {
      var txt = (seps[i].textContent || '').replace(/[\s·|/]+/g, '');
      if (!txt && seps[i].getAttribute('data-lf-hidden') !== '1') {
        setElHidden(seps[i], true);
        scrubHiddenEls.push(seps[i]);
      }
    }
  }
  function applyScrub() {
    if (scrubApplied) {
      /* 二次及以后：只做文本再清洗（app 可能在 render/updateStatusUI 后重新写入内部词） */
      for (var r0 = 0; r0 < SCRUB_ROOTS.length; r0++) {
        var roots0 = qsa(document, SCRUB_ROOTS[r0]);
        for (var j0 = 0; j0 < roots0.length; j0++) scrubTextNodes(roots0[j0], SCRUB_REPLACEMENTS);
      }
      scrubPageCopy();
      return;
    }
    for (var i = 0; i < SCRUB_ROOTS.length; i++) {
      var roots = qsa(document, SCRUB_ROOTS[i]);
      for (var j = 0; j < roots.length; j++) {
        scrubTextNodes(roots[j], SCRUB_REPLACEMENTS);
        scrubAttrs(roots[j]);
      }
    }
    scrubPageCopy();
    hideEmptySeparators();
    scrubApplied = true;
  }
  function restoreScrub() {
    if (!scrubApplied) return;
    for (var i = scrubRegistry.length - 1; i >= 0; i--) {
      var r = scrubRegistry[i];
      try {
        if (r.type === 'text') r.node.nodeValue = r.orig;
        else r.el.setAttribute(r.name, r.orig);
      } catch (e) { /* noop */ }
    }
    scrubRegistry = [];
    for (var h = 0; h < scrubHiddenEls.length; h++) {
      try { scrubHiddenEls[h].removeAttribute('data-lf-hidden'); } catch (e2) { /* noop */ }
    }
    scrubHiddenEls = [];
    scrubbedNodes = (typeof WeakSet === 'function') ? new WeakSet() : null;
    scrubApplied = false;
  }
  function removeProviderBadge() {
    if (providerBadge && providerBadge.parentNode) providerBadge.parentNode.removeChild(providerBadge);
    providerBadge = null;
  }
  function ensureProviderBadge() {
    if (!document.body) return;
    if (providerBadge && providerBadge.parentNode) return;
    providerBadge = document.createElement('div');
    providerBadge.className = 'lf-provider-badge';
    providerBadge.setAttribute('role', 'status');
    providerBadge.innerHTML = '<b>服务商模式</b><span>内部预览</span>' +
      '<button type="button" data-lf-exit-provider="1">退出</button>';
    var btn = providerBadge.querySelector('[data-lf-exit-provider]');
    if (btn) btn.addEventListener('click', function () { exitProvider({ redirect: true }); });
    document.body.appendChild(providerBadge);
  }
  function applyShell(root) {
    ensureStyle();
    if (root && root.nodeType !== 1) root = null;
    var provider = applyModeState();
    if (root) { /* 可选：只处理某容器；默认仍处理壳层 */ }
    hideLegacy(provider);
    applyNavVisibility(provider);
    if (provider) removeScrubIfNeeded();
    if (provider) {
      ensureProviderBadge();
    } else {
      removeProviderBadge();
      applyScrub();
    }
    document.documentElement.setAttribute('data-lf-brief-status', getBriefStatus());
    return provider;
  }
  function removeScrubIfNeeded() { restoreScrub(); }

  /* ------------------------------------------------------------------- brief */
  function unwrapBrief(b) {
    if (!b || typeof b !== 'object') return null;
    if (b.brief && typeof b.brief === 'object' && (b.brief.answers || b.brief.modules || b.brief.responses || b.brief.complete)) {
      var inner = b.brief;
      if (inner.complete == null && b.complete != null) inner.complete = b.complete;
      if (inner.status == null && b.status != null) inner.status = b.status;
      return inner;
    }
    return b;
  }
  function isValidBrief(brief) {
    var b = unwrapBrief(brief);
    if (!b || typeof b !== 'object' || Array.isArray(b)) return false;
    var complete = b.complete === true || b.completed === true || b.status === 'complete' || b.state === 'complete';
    if (!complete) return false;
    return isNonEmptyContainer(b.answers) || isNonEmptyContainer(b.modules) ||
      isNonEmptyContainer(b.responses) || isNonEmptyContainer(b.brief);
  }
  function isDraftLike(b) {
    if (!b || typeof b !== 'object' || Array.isArray(b)) return false;
    var draft = b.draft === true || b.status === 'draft' || b.complete === false;
    return (draft || isNonEmptyContainer(b.answers) || isNonEmptyContainer(b.modules) || isNonEmptyContainer(b.responses) || b.step != null) &&
      !isValidBrief(b);
  }
  function getBrief() {
    var b = parseJson(lsGet(CONFIG.briefKey));
    return isValidBrief(b) ? unwrapBrief(b) : null;
  }
  function getDraft() {
    var d = parseJson(lsGet(CONFIG.draftKey));
    if (d && typeof d === 'object') return d;
    var b = parseJson(lsGet(CONFIG.briefKey));
    if (isDraftLike(b)) return b;
    return null;
  }
  function getBriefStatus() {
    if (isValidBrief(parseJson(lsGet(CONFIG.briefKey)))) return 'complete';
    if (getDraft()) return 'draft';
    return 'empty';
  }
  function hasBrief() { return getBriefStatus() === 'complete'; }
  function saveDraft(draft, opts) {
    opts = opts || {};
    var d = (draft && typeof draft === 'object') ? draft : {};
    d = JSON.parse(JSON.stringify(d));
    if (d.complete === true) d.complete = false;
    if (!d.status) d.status = 'draft';
    d.draft = true;
    d.updated_at = d.updated_at || new Date().toISOString();
    if (!d.schema_version && !d.schema) d.schema_version = 'v2';
    lsSet(CONFIG.draftKey, JSON.stringify(d));
    dispatch('lf:mode:draft-saved', { draft: d });
    return { ok: true, draft: d, status: getBriefStatus() };
  }
  function completeBrief(brief, opts) {
    opts = opts || {};
    var b = (brief && typeof brief === 'object') ? JSON.parse(JSON.stringify(brief)) : {};
    if (b.brief && typeof b.brief === 'object' && (b.brief.answers || b.brief.modules)) b = b.brief;
    if (!b.complete && !b.completed) b.complete = true;
    b.status = 'complete';
    b.complete = true;
    b.completed_at = b.completed_at || new Date().toISOString();
    if (!b.schema_version && !b.schema) b.schema_version = 'v2';
    if (!isValidBrief(b)) {
      /* 容忍前端只传 answers：补最小契约；仍无答案则拒绝 */
      if (!isNonEmptyContainer(b.answers) && !isNonEmptyContainer(b.modules) && !isNonEmptyContainer(b.responses)) {
        return { ok: false, error: 'EMPTY_BRIEF', message: 'brief 需要至少一个非空 answers/modules/responses', status: getBriefStatus() };
      }
    }
    lsSet(CONFIG.briefKey, JSON.stringify(b));
    lsDel(CONFIG.draftKey);
    resumeFirstRun();
    if (document.documentElement) document.documentElement.setAttribute('data-lf-brief-status', 'complete');
    if (opts.sync !== false) { try { syncBriefToBackend(b); } catch (e) { /* noop */ } }
    dispatch('lf:mode:brief-complete', { brief: b });
    return { ok: true, status: 'complete', brief: b };
  }
  function syncBriefToBackend(brief) {
    var body = JSON.stringify({ brief: brief, brief_id: (brief && (brief.id || brief.brief_id)) || null });
    if (!CONFIG.briefEndpoint) return; /* v3：不向后端双写，避免客户 console 400 */
    var endpoints = [CONFIG.briefEndpoint].concat(CONFIG.briefEndpointFallbacks || []);
    function attempt(i) {
      if (i >= endpoints.length) return Promise.resolve(false);
      if (typeof global.fetch !== 'function') return Promise.resolve(false);
      return global.fetch(endpoints[i], {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body
      }).then(function (r) { return r && r.ok ? true : attempt(i + 1); })
        .catch(function () { return attempt(i + 1); });
    }
    return attempt(0);
  }
  function restartBrief(opts) {
    opts = opts || {};
    var prev = getBrief() || getDraft();
    if (prev) {
      try { lsSet(CONFIG.prevKey, JSON.stringify({ archived_at: new Date().toISOString(), brief: prev })); } catch (e) { /* noop */ }
    }
    lsDel(CONFIG.briefKey);
    lsDel(CONFIG.draftKey);
    resumeFirstRun();
    if (document.documentElement) document.documentElement.setAttribute('data-lf-brief-status', getBriefStatus());
    dispatch('lf:mode:brief-restarted', { archived: !!prev });
    return { ok: true, archived: !!prev, status: getBriefStatus() };
  }
  function restorePreviousBrief() {
    var p = parseJson(lsGet(CONFIG.prevKey));
    if (!p || typeof p !== 'object') return { ok: false, error: 'NO_PREVIOUS_BRIEF', status: getBriefStatus() };
    var b = p.brief || p;
    lsSet(CONFIG.briefKey, JSON.stringify(b));
    lsDel(CONFIG.prevKey);
    dispatch('lf:mode:brief-restored', { brief: b });
    return { ok: true, brief: b, status: getBriefStatus() };
  }
  function clearBrief() {
    lsDel(CONFIG.briefKey); lsDel(CONFIG.draftKey);
    return { ok: true, status: getBriefStatus() };
  }
  function clearAllData(opts) {
    opts = opts || {};
    var removed = [];
    var prefixes = opts.prefixes || CONFIG.clearKeyPrefixes;
    function sweep(storage, label) {
      if (!storage) return;
      var keys = [];
      try {
        for (var i = 0; i < storage.length; i++) keys.push(storage.key(i));
      } catch (e) { return; }
      for (var j = 0; j < keys.length; j++) {
        var k = keys[j];
        if (!k) continue;
        var hit = (k === CONFIG.briefKey || k === CONFIG.draftKey || k === CONFIG.prevKey || k === CONFIG.deepseekKey);
        if (!hit) { for (var p = 0; p < prefixes.length; p++) { if (k.indexOf(prefixes[p]) === 0) { hit = true; break; } } }
        if (hit) { try { storage.removeItem(k); removed.push(label + k); } catch (e2) { /* noop */ } }
      }
    }
    sweep(global.localStorage, 'local:');
    sweep(global.sessionStorage, 'session:');
    try { if (LF.api && typeof LF.api.clearSettings === 'function') LF.api.clearSettings(); } catch (e) { /* noop */ }
    if (document.documentElement) document.documentElement.setAttribute('data-lf-brief-status', 'empty');
    dispatch('lf:mode:data-cleared', { removed: removed });
    return { ok: true, removed: removed, status: getBriefStatus(), mode: isProvider() ? 'provider' : 'customer' };
  }

  /* ---------------------------------------------------------- first-run gate */
  function isFirstRunDeferred() { return ssGet(CONFIG.deferKey) === '1'; }
  function deferFirstRun() {
    ssSet(CONFIG.deferKey, '1');
    dispatch('lf:mode:gate-deferred', {});
    return { ok: true, deferred: true };
  }
  function resumeFirstRun() { ssDel(CONFIG.deferKey); return { ok: true, deferred: false }; }
  function isSurveyReady() {
    if (CONFIG.surveyReady === true) return true;
    if (CONFIG.surveyReady === false) return false;
    try {
      if (LF.pages && typeof LF.pages.survey !== 'undefined') return true;
      if (document.documentElement && document.documentElement.hasAttribute('data-lf-survey-ready')) return true;
    } catch (e) { /* noop */ }
    return false;
  }
  function firstRunGate(arg) {
    bootstrapProviderFlag();
    var provider = isProvider();
    var status;
    if (typeof arg === 'boolean') status = arg ? 'complete' : 'empty';
    else if (arg && typeof arg === 'object') {
      if (arg.hasBrief === true || arg.complete === true) status = 'complete';
      else if (arg.hasBrief === false) status = 'empty';
      else status = arg.status || getBriefStatus();
    } else status = getBriefStatus();
    var deferred = isFirstRunDeferred();
    var required = false; /* v3：取消首启强制量表，量表为可选入口 */
    return {
      required: required,
      allow: !required,
      allowed: !required,
      status: status,
      mode: provider ? 'provider' : 'customer',
      redirect: null,
      redirectTo: null,
      continueRoute: '#/survey',
      deferred: deferred,
      reason: null,
      resume: status === 'draft'
    };
  }

  /* ------------------------------------------------------------------ routes */
  function resolveRoute(name) {
    var r = cleanRouteName(name);
    if (Object.prototype.hasOwnProperty.call(ROUTE_ALIASES, r)) return ROUTE_ALIASES[r];
    return r || 'home';
  }
  function isInternalRoute(name) {
    return INTERNAL_ROUTES.indexOf(resolveRoute(name)) >= 0;
  }
  function isCustomerRoute(name) {
    return CUSTOMER_ROUTES.indexOf(resolveRoute(name)) >= 0;
  }
  function isGateExempt(route) {
    for (var i = 0; i < CONFIG.gateExemptRoutes.length; i++) {
      if (resolveRoute(CONFIG.gateExemptRoutes[i]) === route) return true;
    }
    return false;
  }
  function deny(route, requested, redirectTo, notice, reason, status, provider) {
    return {
      allow: false, allowed: false, route: route, requested: requested,
      redirect: redirectTo, redirectTo: redirectTo, notice: notice || null,
      reason: reason, mode: provider ? 'provider' : 'customer', briefStatus: status
    };
  }
  function permit(route, requested, status, provider) {
    return {
      allow: true, allowed: true, route: route, requested: requested,
      redirect: null, redirectTo: null, notice: null,
      reason: null, mode: provider ? 'provider' : 'customer', briefStatus: status
    };
  }
  /**
   * 路由守卫。
   * @param {string} name 路由名（可含 #/、别名）
   * @param {object} [params] 路由参数（保留）
   * @param {object} [opts] {ignoreFirstRun:boolean}
   * @returns {{allow:boolean, allowed:boolean, route:string, requested:string,
   *            redirect:string|null, redirectTo:string|null, notice:string|null,
   *            reason:string|null, mode:string, briefStatus:string}}
   */
  function guardRoute(name, params, opts) {
    opts = opts || {};
    bootstrapProviderFlag();
    var provider = isProvider();
    var requested = cleanRouteName(name) || 'home';
    var status = getBriefStatus();

    /* 1) provider 开关路由 */
    if (requested === 'provider') {
      if (!provider) {
        setProvider(true);
        return deny('dashboard', requested, CONFIG.providerHome, null, 'enter-provider', status, true);
      }
      return deny('dashboard', requested, CONFIG.providerHome, null, 'provider-home', status, true);
    }

    var route = resolveRoute(requested);

    /* 2) 别名归一（旧链接兼容） */
    if (requested !== route) {
      return deny(route, requested, '#/' + route, null, 'route-alias', status, provider);
    }

    /* 3) 内部页：客户阻断 / provider 放行 */
    if (isInternalRoute(route)) {
      if (provider) return permit(route, requested, status, provider);
      return deny(route, requested, CONFIG.customerHome, NOTICE_PROVIDER_ONLY, 'internal-route', status, provider);
    }

    /* 4) v3：首启不强制量表（量表为可选入口，任何页面不得因缺 brief 重定向） */

    /* 5) 未知路由：放行（由前端 404/兜底处理），但内部路由已在上方阻断 */
    return permit(route, requested, status, provider);
  }

  /* ------------------------------------------------------------------ notify */
  var lastNotice = { msg: '', at: 0 };
  function notify(msg, opts) {
    opts = opts || {};
    if (!msg) return;
    var now = Date.now();
    if (lastNotice.msg === msg && now - lastNotice.at < 2500) return;
    lastNotice = { msg: msg, at: now };
    if (LF.toast && typeof LF.toast === 'function') {
      try {
        LF.toast({ type: 'warn', title: opts.title || '暂时无法访问', msg: msg, timeout: 3600 });
        return;
      } catch (e) { /* fallthrough */ }
    }
    fallbackBanner(msg, opts.timeout);
  }
  function fallbackBanner(msg, timeout) {
    if (!document.body) return;
    var old = document.getElementById('lf-mode-banner');
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var el = document.createElement('div');
    el.id = 'lf-mode-banner';
    el.setAttribute('role', 'alert');
    el.textContent = msg;
    document.body.appendChild(el);
    global.setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, timeout || 3600);
  }

  /* ----------------------------------------------------------- provider mode */
  function enterProvider(opts) {
    opts = opts || {};
    setProvider(true);
    applyShell();
    dispatch('lf:mode:change', { mode: 'provider' });
    if (opts.redirect) go(opts.redirect === true ? CONFIG.providerHome : opts.redirect);
    return probe();
  }
  function exitProvider(opts) {
    opts = opts || {};
    setProvider(false);
    stripProviderParam();
    applyShell();
    dispatch('lf:mode:change', { mode: 'customer' });
    if (opts.redirect) go(opts.redirect === true ? CONFIG.customerHome : opts.redirect);
    return probe();
  }

  /* ------------------------------------------------------------- auto guards */
  function shouldAutoGuard() { return CONFIG.autoGuard !== false; }
  function autoSurveyReady() {
    if (CONFIG.autoFirstRun === true) return true;
    if (CONFIG.autoFirstRun === false) return false;
    return isSurveyReady();
  }
  function onHashChangeGuard() {
    if (!shouldAutoGuard() || !document.body) return;
    var h = hashRoute();
    if (!h) return;
    var g;
    try {
      g = guardRoute(h, null, { ignoreFirstRun: !autoSurveyReady() });
    } catch (e) { return; }
    if (g.redirectTo) {
      if (g.notice) notify(g.notice);
      go(g.redirectTo);
    } else if (g.notice) {
      notify(g.notice);
    }
    try { applyShell(); } catch (e) { /* noop */ }
  }
  function onDocumentClickGuard(e) {
    if (!shouldAutoGuard() || isProvider()) return;
    var t = e && e.target;
    if (!t || !t.closest) return;
    var a = t.closest('a[href]');
    if (!a) return;
    var href = a.getAttribute('href') || '';
    if (href.charAt(0) !== '#') return;
    var route = cleanRouteName(href);
    if (!route || route === 'provider') return;
    if (isInternalRoute(route)) {
      e.preventDefault();
      notify(NOTICE_PROVIDER_ONLY);
      go(CONFIG.customerHome);
    }
  }
  function installListeners() {
    if (listenersInstalled) return;
    listenersInstalled = true;
    global.addEventListener('hashchange', onHashChangeGuard);
    document.addEventListener('click', onDocumentClickGuard, true);
  }
  function init(opts) {
    opts = opts || {};
    if (opts.surveyReady != null) CONFIG.surveyReady = opts.surveyReady;
    if (opts.autoFirstRun != null) CONFIG.autoFirstRun = opts.autoFirstRun;
    bootstrapProviderFlag();
    ensureStyle();
    initDone = true;
    installListeners();
    if (document.body) {
      applyShell();
      /* 首启门自动落地：仅当 survey 页已就绪时，把用户带到向导（不改变 provider 模式） */
      if (shouldAutoGuard() && autoSurveyReady() && !isProvider()) {
        var hr = hashRoute();
        if (!hr) hr = 'home';
        var g = guardRoute(hr, null);
        if (g.redirectTo) go(g.redirectTo);
      }
    } else {
      document.addEventListener('DOMContentLoaded', function () {
        ensureStyle();
        applyShell();
        if (shouldAutoGuard() && autoSurveyReady() && !isProvider()) {
          var hr = hashRoute();
          if (!hr) hr = 'home';
          var g = guardRoute(hr, null);
          if (g.redirectTo) go(g.redirectTo);
        }
      });
    }
    dispatch('lf:mode:ready', probe());
    return probe();
  }
  function probe() {
    var provider = isProvider();
    var internalNavVisible = 0;
    var items = qsa(document, '.nav-item[data-route]');
    for (var i = 0; i < items.length; i++) {
      var route = cleanRouteName(items[i].getAttribute('data-route'));
      if (isInternalRoute(route) && !items[i].hasAttribute('data-lf-hidden') && items[i].getAttribute('data-lf-hidden') !== '1') internalNavVisible++;
    }
    return {
      version: VERSION,
      mode: provider ? 'provider' : 'customer',
      provider: provider,
      customer: !provider,
      briefStatus: getBriefStatus(),
      deferred: isFirstRunDeferred(),
      hash: (global.location && global.location.hash) || '',
      route: resolveRoute(hashRoute()),
      providerHome: CONFIG.providerHome,
      customerHome: CONFIG.customerHome,
      gateRoute: CONFIG.gateRoute,
      surveyReady: isSurveyReady(),
      internalNavVisible: internalNavVisible,
      providerBadge: !!(providerBadge && providerBadge.parentNode),
      storage: { brief: CONFIG.briefKey, draft: CONFIG.draftKey, provider: CONFIG.providerKey }
    };
  }

  /* -------------------------------------------------------------- page meta */
  /**
   * 页面 meta 桥接（app.js 可选调用）：返回规范化后的页面元信息。
   * @param {string} name 路由名（可含别名）
   * @param {object} [base] 前端 PAGE_META[name] 原始对象
   */
  function pageMeta(name, base) {
    var m = {};
    if (base && typeof base === 'object') {
      for (var k in base) { if (Object.prototype.hasOwnProperty.call(base, k)) m[k] = base[k]; }
    }
    var route = resolveRoute(name);
    var provider = isProvider();
    m.route = route;
    m.mode = provider ? 'provider' : 'customer';
    m.internal = isInternalRoute(route);
    m.briefStatus = getBriefStatus();
    if (m.internal && !provider && m.title) m.title = NOTICE_PROVIDER_ONLY;
    return m;
  }

  /* --------------------------------------------------------------- audit copy */
  function auditCustomerCopy(opts) {
    opts = opts || {};
    if (isProvider() && !opts.force) return { ok: true, skipped: 'provider-mode', hits: [], warns: [] };
    var scopeSel = opts.scope || '#sidebar, header.topbar, .topbar, footer, .footer, #view, main#view, nav, .nav';
    var scopes = qsa(document, scopeSel);
    var hits = [], warns = [], scanned = 0;
    var seen = {};
    function visible(el) {
      if (!el || !el.getBoundingClientRect) return false;
      if (el.hasAttribute && (el.hasAttribute('data-lf-hidden') || el.hasAttribute('hidden') || el.getAttribute('aria-hidden') === 'true')) return false;
      if (el.closest && el.closest('[data-lf-hidden],[hidden],[aria-hidden="true"],[data-lf-allow-internal]')) return false;
      var r = el.getBoundingClientRect();
      if (!r || (r.width === 0 && r.height === 0)) {
        if (el.offsetParent === null && el !== document.body) return false;
      }
      var st = global.getComputedStyle ? global.getComputedStyle(el) : null;
      if (st && (st.display === 'none' || st.visibility === 'hidden')) return false;
      return true;
    }
    function record(kind, token, text, el) {
      var key = kind + '|' + token + '|' + text.slice(0, 60);
      if (seen[key]) return;
      seen[key] = 1;
      var item = { token: token, text: text.slice(0, 160), tag: el && el.tagName ? el.tagName.toLowerCase() : '', id: (el && el.id) || '', cls: (el && el.className && String(el.className).slice(0, 60)) || '' };
      if (kind === 'tier1') hits.push(item); else warns.push(item);
    }
    for (var s = 0; s < scopes.length; s++) {
      var walker;
      try { walker = document.createTreeWalker(scopes[s], 4, null, false); } catch (e) { continue; }
      var node = walker.nextNode();
      while (node) {
        var p = node.parentElement;
        if (!p || !visible(p) || (p.closest && p.closest('[data-lf-allow-internal]'))) { node = walker.nextNode(); continue; }
        var text = String(node.nodeValue || '').trim();
        if (text) {
          scanned++;
          var m;
          TIER1.lastIndex = 0;
          while ((m = TIER1.exec(text)) !== null) record('tier1', m[0], text, p);
          TIER2.lastIndex = 0;
          while ((m = TIER2.exec(text)) !== null) record('tier2', m[0], text, p);
        }
        node = walker.nextNode();
      }
    }
    /* 可见内部导航项 */
    var navItems = qsa(document, '.nav-item[data-route]');
    for (var n = 0; n < navItems.length; n++) {
      var route = cleanRouteName(navItems[n].getAttribute('data-route'));
      var hidden = navItems[n].hasAttribute('data-lf-hidden') || navItems[n].getAttribute('data-lf-hidden') === '1';
      if (isInternalRoute(route) && !hidden) record('tier1', '内部导航:' + route, navItems[n].textContent || '', navItems[n]);
    }
    return {
      ok: hits.length === 0,
      mode: isProvider() ? 'provider' : 'customer',
      scanned: scanned,
      hits: hits,
      warns: opts.includeWarns === false ? [] : warns
    };
  }

  /* ------------------------------------------------------------------- expose */
  LF.mode = {
    __lfMode: true,
    version: VERSION,
    config: CONFIG,
    NAV: NAV,
    PROVIDER_NAV: PROVIDER_NAV,
    INTERNAL_ROUTES: INTERNAL_ROUTES,
    CUSTOMER_ROUTES: CUSTOMER_ROUTES,
    ROUTE_ALIASES: ROUTE_ALIASES,
    NOTICE_PROVIDER_ONLY: NOTICE_PROVIDER_ONLY,

    /* mode */
    isProvider: isProvider,
    isCustomer: isCustomer,
    enterProvider: enterProvider,
    exitProvider: exitProvider,
    get mode() { bootstrapProviderFlag(); return isProvider() ? 'provider' : 'customer'; },

    /* routes */
    resolveRoute: resolveRoute,
    cleanRouteName: cleanRouteName,
    isInternalRoute: isInternalRoute,
    isCustomerRoute: isCustomerRoute,
    guardRoute: guardRoute,

    /* first-run gate + brief */
    firstRunGate: firstRunGate,
    getBriefStatus: getBriefStatus,
    hasBrief: hasBrief,
    isValidBrief: isValidBrief,
    getBrief: getBrief,
    getDraft: getDraft,
    saveDraft: saveDraft,
    completeBrief: completeBrief,
    restartBrief: restartBrief,
    restorePreviousBrief: restorePreviousBrief,
    clearBrief: clearBrief,
    clearAllData: clearAllData,
    deferFirstRun: deferFirstRun,
    resumeFirstRun: resumeFirstRun,
    isFirstRunDeferred: isFirstRunDeferred,
    syncBriefToBackend: syncBriefToBackend,

    /* shell / ui */
    init: init,
    applyShell: applyShell,
    notify: notify,
    setSurveyReady: function (v) { CONFIG.surveyReady = !!v; return CONFIG.surveyReady; },
    isSurveyReady: isSurveyReady,

    /* audit / probe */
    auditCustomerCopy: auditCustomerCopy,
    probe: probe,
    pageMeta: pageMeta,
    getPageMeta: pageMeta
  };
  global.LFMode = LF.mode; /* product-frontend 兜底层兼容 */

  /* 自动初始化：不依赖 app.js 接入也保证壳层清理/内部页守卫生效 */
  var booted = false;
  function initiateOnce() {
    if (booted) return;
    booted = true;
    try { init(); } catch (e) { try { applyShell(); } catch (e2) { /* noop */ } }
  }
  if (CONFIG.autoInit !== false) {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initiateOnce);
    else initiateOnce();
  }
})(typeof window !== 'undefined' ? window : this);
