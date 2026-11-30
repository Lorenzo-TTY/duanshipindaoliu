/* =============================================================================
   LIVEFLOW Quant Studio · Round4 客户/服务商双模式 + 首启门 + 导航
   - 客户模式（默认）：浅色美妆主题；导航=首页/生成脚本/我的视频/视频诊断/帮我看看/设置
   - 服务商模式（?provider=1 / #/provider / localStorage）：深色主题；额外显示内部页
   - 优先复用 product-infoarch 的 window.LFMode / window.MODE（若存在），否则本文件兜底。
   ========================================================================== */
(function () {
  'use strict';
  var LF = (window.LF = window.LF || {});
  /* mode.js（product-infoarch）为唯一实现：已加载时本文件不覆盖，仅补设置页/主题桥接辅助 */
  if (window.LFMode || (LF.mode && typeof LF.mode.guardRoute === 'function')) {
    if (!LF.mode) LF.mode = window.LFMode;
    LF.shell = {
      extra: function () { return ''; },
      bindExtra: function () { /* noop */ }
    };
    return;
  }
  var KEY = { mode: 'lf.mode.v1', brief: 'lf.brief.v1', draft: 'lf.survey.draft.v1', script: 'lf.script.current.v1' };

  var CUSTOMER_NAV = [
    { name: 'home', label: '首页', icon: 'home', route: '#/home' },
    { name: 'survey', label: '生成脚本', icon: 'edit', route: '#/survey', badge: 'NEW' },
    { name: 'workspace', label: '我的视频', icon: 'workspace', route: '#/workspace' },
    { name: 'analyze', label: '视频诊断', icon: 'analyze', route: '#/analyze' },
    { name: 'assistant', label: '帮我看看', icon: 'assistant', route: '#/assistant' },
    { name: 'settings', label: '设置', icon: 'settings', action: 'settings' }
  ];
  var PROVIDER_NAV = [
    { section: '客户视角' },
    { name: 'home', label: '首页（客户）', icon: 'home', route: '#/home' },
    { name: 'survey', label: '生成脚本', icon: 'edit', route: '#/survey' },
    { name: 'workspace', label: '我的视频', icon: 'workspace', route: '#/workspace' },
    { name: 'analyze', label: '视频诊断', icon: 'analyze', route: '#/analyze' },
    { name: 'assistant', label: '帮我看看', icon: 'assistant', route: '#/assistant' },
    { section: '服务商内部' },
    { name: 'dashboard', label: '内部工作台', icon: 'dashboard', route: '#/dashboard', internal: true },
    { name: 'cases', label: '案例库', icon: 'cases', route: '#/cases', internal: true },
    { name: 'model', label: '模型与口径', icon: 'model', route: '#/model', internal: true },
    { name: 'skill', label: '技能与评测', icon: 'skill', route: '#/skill', internal: true },
    { name: 'provider', label: '模式与数据', icon: 'settings', route: '#/provider' }
  ];
  var INTERNAL = ['dashboard', 'cases', 'model', 'skill'];
  var CUSTOMER_DEFAULT = 'home';
  var PROVIDER_DEFAULT = 'dashboard';

  function safeGet(k, fb) { try { var v = localStorage.getItem(k); return v == null ? fb : JSON.parse(v); } catch (e) { return fb; } }
  function safeSet(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } }
  function safeDel(k) { try { localStorage.removeItem(k); } catch (e) { /* noop */ } }

  var M = (LF.mode = {
    state: { mode: 'customer', providerEnabled: true, capability: {}, initialized: false },
    KEYS: KEY,
    CUSTOMER_NAV: CUSTOMER_NAV,
    PROVIDER_NAV: PROVIDER_NAV,
    INTERNAL: INTERNAL
  });

  /* ---------- mode detection ---------- */
  M.isProvider = function () { return M.state.mode === 'provider'; };
  M.isCustomer = function () { return M.state.mode !== 'provider'; };
  M.detect = function () {
    try {
      var q = new URLSearchParams(location.search || '');
      if (q.get('provider') === '1' || q.get('mode') === 'provider' || location.hash === '#/provider') return 'provider';
    } catch (e) { /* noop */ }
    var saved = safeGet(KEY.mode, 'customer');
    return saved === 'provider' ? 'provider' : 'customer';
  };
  M.setMode = function (mode, opts) {
    mode = mode === 'provider' ? 'provider' : 'customer';
    M.state.mode = mode;
    safeSet(KEY.mode, mode);
    M.applyTheme();
    M.renderNav();
    M.updateChrome();
    if (opts && opts.reload) { location.reload(); return; }
    var target = mode === 'provider' ? '#/dashboard' : '#/home';
    if (LF.navigate) LF.navigate(target); else location.hash = target;
    M.toast(mode === 'provider' ? '已切换到服务商模式（内部页面可见）' : '已切换到客户模式（内部页面已隐藏）', 'ok');
  };
  M.toggleProvider = function () { M.setMode(M.isProvider() ? 'customer' : 'provider'); };

  /* ---------- theme ---------- */
  M.readVar = function (name, fb) {
    try {
      var v = getComputedStyle(document.documentElement).getPropertyValue(name).trim() || getComputedStyle(document.body).getPropertyValue(name).trim();
      return v || fb;
    } catch (e) { return fb; }
  };
  M.applyTheme = function () {
    var light = M.isCustomer();
    var html = document.documentElement;
    if (light) html.classList.remove('provider-theme'); else html.classList.add('provider-theme');
    if (document.body) document.body.classList.toggle('theme-customer', light);
    if (document.body) document.body.classList.toggle('theme-provider', !light);
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', light ? '#FDF8F4' : '#0B1220');
    // brand logo: light variant for light theme
    var logo = document.querySelector('.brand-logo');
    if (logo) logo.setAttribute('src', light ? 'assets/brand/logo-lockup-light.svg' : 'assets/brand/logo-nav-dark.svg');
    if (logo) logo.style.height = light ? '44px' : '38px';
    // chart palette
    try { if (LF.charts && LF.charts.setTheme) LF.charts.setTheme(light ? 'light' : 'dark'); } catch (e) { /* noop */ }
    if (window.MOTION && window.MOTION.refresh) { try { window.MOTION.refresh(document); } catch (e) { /* noop */ } }
  };

  /* ---------- first-run gate & route guard ---------- */
  M.getBrief = function () { return safeGet(KEY.brief, null); };
  M.saveBrief = function (brief) { return safeSet(KEY.brief, brief); };
  M.clearBrief = function () { safeDel(KEY.brief); safeDel(KEY.draft); safeDel(KEY.script); };
  M.hasBrief = function () { var b = M.getBrief(); return !!(b && (b.completed || b.modules)); };
  M.getDraft = function () { return safeGet(KEY.draft, null); };
  M.saveDraft = function (draft) { return safeSet(KEY.draft, draft); };
  M.clearDraft = function () { safeDel(KEY.draft); };
  M.getScript = function () { return safeGet(KEY.script, null); };
  M.saveScript = function (s) { return safeSet(KEY.script, s); };
  M.defaultRoute = function () { return M.isProvider() ? PROVIDER_DEFAULT : (M.hasBrief() ? 'home' : 'survey'); };
  M.routeAllowed = function (name) {
    if (M.isProvider()) return true;
    if (INTERNAL.indexOf(name) >= 0) return false;
    return true;
  };
  M.guard = function (name) {
    if (M.routeAllowed(name)) return true;
    M.toast('该功能仅服务商模式可用（客户版已隐藏内部数据）', 'warn');
    location.hash = '#/' + CUSTOMER_DEFAULT;
    return false;
  };
  /** called from app.render before page render; returns false when it took over */
  M.beforeRender = function (name, params) {
    if (M.isProvider()) return true;
    if (!M.routeAllowed(name)) { M.guard(name); return false; }
    // 首启门：客户模式且无 brief → 强制量表（survey 自身/演示参数除外）
    var bypass = params && (params.demo || params.skipgate === '1' || params.provider === '1');
    if (!M.hasBrief() && !bypass && name !== 'survey') {
      location.hash = '#/survey?welcome=1';
      return false;
    }
    return true;
  };

  /* ---------- nav ---------- */
  function icon(name) { return LF.icon ? LF.icon(name, 18) : ''; }
  M.renderNav = function () {
    var nav = document.getElementById('nav');
    if (!nav) return;
    var items = M.isProvider() ? PROVIDER_NAV : CUSTOMER_NAV;
    var html = '';
    var section = '';
    items.forEach(function (it) {
      if (it.section) { section = it.section; html += '<div class="nav-label">' + it.section + '</div>'; return; }
      if (it.name === 'settings') {
        html += '<div class="nav-label">系统</div><button class="nav-item nav-btn" type="button" data-action="settings"><span class="nav-ico">' + icon(it.icon) + '</span><span class="nav-txt">' + it.label + '</span></button>';
        return;
      }
      html += '<a class="nav-item" href="' + it.route + '" data-route="' + it.name + '">' +
        '<span class="nav-ico">' + icon(it.icon) + '</span><span class="nav-txt">' + it.label + '</span>' +
        (it.badge ? '<span class="nav-tag">' + it.badge + '</span>' : '') +
        (it.internal ? '<span class="nav-count" style="font-size:8px">内部</span>' : '') + '</a>';
    });
    html += '<div class="nav-label">系统</div>' +
      '<button class="nav-item nav-btn" type="button" data-action="settings"><span class="nav-ico">' + icon('settings') + '</span><span class="nav-txt">设置</span></button>' +
      '<button class="nav-item nav-btn" type="button" data-action="reload-api"><span class="nav-ico">' + icon('refresh') + '</span><span class="nav-txt">重连 API</span></button>';
    nav.innerHTML = html;
    M.updateChrome();
  };
  M.updateChrome = function () {
    var modeBadge = document.getElementById('modeBadge');
    if (modeBadge) {
      modeBadge.style.display = '';
      modeBadge.className = 'badge ' + (M.isProvider() ? 'badge-purple' : 'badge-cyan');
      modeBadge.innerHTML = '<i class="bdot"></i><span class="btxt">' + (M.isProvider() ? '服务商模式' : '客户版') + '</span>';
    }
    var navCount = document.getElementById('navCaseCount');
    if (navCount) navCount.style.display = 'none';
  };

  /* ---------- page meta (customer wording) ---------- */
  M.pageMeta = function (name, base) {
    var META = {
      home: { title: '首页', kicker: 'HOME', sub: '填写本次推广信息，生成可以照着拍的短视频脚本' },
      survey: { title: '生成脚本', kicker: 'CREATE', sub: '回答问题（约 2–3 分钟），生成分秒脚本与拍摄清单' },
      script: { title: '脚本工作台', kicker: 'SCRIPT', sub: '按分秒拍摄的脚本、镜头与素材清单，以及基于模型的拍摄前评估' },
      workspace: { title: '我的视频', kicker: 'MY VIDEOS', sub: '把拍好的视频拖进来，批量做导流效果诊断' },
      analyze: { title: '视频诊断', kicker: 'DIAGNOSIS', sub: '看这条视频的内容结构、导流潜力和具体优化建议' },
      assistant: { title: '帮我看看', kicker: 'AI', sub: '用大白话问，帮你分析脚本、视频和优化方向' },
      provider: { title: '模式与数据', kicker: 'PROVIDER', sub: '客户/服务商模式切换与数据清空（内部）' },
      settings: { title: '设置', kicker: 'SETTINGS', sub: 'DeepSeek、品牌与品类、本地数据' }
    };
    if (M.isCustomer()) {
      return Object.assign({}, base || {}, META[name] || {});
    }
    // provider keeps original labels for internal pages, customer labels for shared pages
    if (['workspace', 'analyze', 'assistant'].indexOf(name) >= 0) return Object.assign({}, base || {}, META[name] || {});
    if (name === 'home') return { title: '首页（客户视角）', kicker: 'HOME', sub: '客户版首页预览（服务商模式）' };
    if (name === 'survey') return META.survey;
    if (name === 'script') return META.script;
    return base || META[name] || {};
  };

  /* ---------- settings additions ---------- */
  M.settingsExtraHTML = function () {
    var brand = safeGet('lf.brand.v1', { brand: '', category: '底妆' });
    return '<div class="field"><label class="lbl">品牌 / 品类（用于脚本措辞）</label>' +
      '<div class="form-grid" style="gap:8px"><input class="input" id="stBrand" placeholder="品牌名（可留空）" value="' + esc(brand.brand || '') + '">' +
      '<select class="select" id="stCategory"><option value="底妆">底妆（粉底/气垫/遮瑕）</option><option value="彩妆">彩妆</option><option value="护肤">护肤</option></select></div></div>' +
      '<div class="note">本地数据：草稿/脚本/量表答案仅存浏览器；清空后首启门会重新要求填写量表。</div>' +
      '<div class="flex gap8 wrap"><button class="btn btn-sm" type="button" data-mode-toggle>切换到' + (M.isProvider() ? '客户模式' : '服务商模式') + '</button>' +
      '<button class="btn btn-sm" type="button" data-clear-local>清空本地数据</button>' +
      '<span class="small faint" style="margin-left:auto">当前：' + (M.isProvider() ? '服务商（内部页面可见）' : '客户版（内部页面隐藏）') + '</span></div>';
  };
  M.bindSettingsExtra = function (wrap, close) {
    var brand = wrap.querySelector('#stBrand'), cat = wrap.querySelector('#stCategory');
    var cur = safeGet('lf.brand.v1', {});
    if (cat && cur.category) cat.value = cur.category;
    if (brand) brand.addEventListener('change', function () { safeSet('lf.brand.v1', { brand: brand.value.trim(), category: cat ? cat.value : '底妆' }); });
    if (cat) cat.addEventListener('change', function () { safeSet('lf.brand.v1', { brand: brand ? brand.value.trim() : '', category: cat.value }); });
    var mt = wrap.querySelector('[data-mode-toggle]');
    if (mt) mt.addEventListener('click', function () { close(); M.setMode(M.isProvider() ? 'customer' : 'provider'); });
    var cl = wrap.querySelector('[data-clear-local]');
    if (cl) cl.addEventListener('click', function () {
      if (!window.confirm('清空本地量表草稿、脚本与品牌设置？')) return;
      M.clearBrief(); safeDel('lf.brand.v1'); safeDel(KEY.script); safeDel(KEY.draft);
      if (LF.toast) LF.toast('本地数据已清空（首启量表将重新出现）', 'ok');
      close();
      location.hash = '#/survey?welcome=1'; location.reload();
    });
  };
  M.getBrand = function () { return safeGet('lf.brand.v1', { brand: '', category: '底妆' }); };

  /* ---------- boot ---------- */
  M.boot = function () {
    M.state.mode = M.detect();
    M.state.initialized = true;
    M.applyTheme();
    M.renderNav();
    M.updateChrome();
    // expose provider badge in topbar
    var badges = document.querySelector('.topbar-badges');
    if (badges && !document.getElementById('modeBadge')) {
      var b = document.createElement('span');
      b.className = 'badge badge-cyan';
      b.id = 'modeBadge';
      badges.insertBefore(b, badges.firstChild);
    }
    M.updateChrome();
    M.state.capability = {};
    return M.state.mode;
  };
  M.toast = function (msg, type) { try { if (LF.toast) LF.toast({ type: type || 'info', msg: msg }); } catch (e) { /* noop */ } };
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }

  /* ---------- provider mode page ---------- */
  M.providerPageHTML = function () {
    return '<div class="page" data-page="provider"><div class="page-head"><div><div class="kicker">PROVIDER · 服务商模式</div>' +
      '<h1 class="page-title">模式与数据 <span class="badge badge-purple">内部</span></h1>' +
      '<div class="page-sub">客户版隐藏内部数据（案例库/模型口径/技能评测）；服务商模式可查看。切换只影响本机浏览器。</div></div></div>' +
      '<div class="grid grid-2">' +
      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico">' + (LF.icon ? LF.icon('settings', 15) : '') + '</span>模式切换</div></div></div>' +
      '<div class="kv"><div class="kv-row"><span class="k">当前模式</span><span class="v">' + (M.isProvider() ? '服务商（内部页面可见）' : '客户版（内部页面隐藏）') + '</span></div>' +
      '<div class="kv-row"><span class="k">客户模式主题</span><span class="v">浅色美妆</span></div>' +
      '<div class="kv-row"><span class="k">服务商模式主题</span><span class="v">深色</span></div></div>' +
      '<div class="flex gap8 wrap" style="margin-top:12px"><button class="btn btn-primary" type="button" data-mode="customer">切到客户模式</button>' +
      '<button class="btn" type="button" data-mode="provider">切到服务商模式</button></div>' +
      '<div class="note" style="margin-top:10px">URL 参数：客户版 <code class="mono">?</code>；服务商：<code class="mono">?provider=1</code> 或 <code class="mono">#/provider</code>。内部页面在客户模式下 URL 直访会被拦截。</div></section>' +
      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico orange">' + (LF.icon ? LF.icon('alert', 15) : '') + '</span>本地数据</div></div></div>' +
      '<div class="kv"><div class="kv-row"><span class="k">量表 brief</span><span class="v">' + (M.hasBrief() ? '已保存' : '无') + '</span></div>' +
      '<div class="kv-row"><span class="k">脚本</span><span class="v">' + (M.getScript() ? '已保存' : '无') + '</span></div>' +
      '<div class="kv-row"><span class="k">草稿</span><span class="v">' + (M.getDraft() ? '有进度' : '无') + '</span></div></div>' +
      '<div class="flex gap8 wrap" style="margin-top:12px"><button class="btn" type="button" data-clear-local>清空本地数据</button>' +
      '<button class="btn" type="button" data-reset-survey>重新填写量表</button></div></section></div></div>';
  };
  M.bindProviderPage = function (el) {
    el.querySelectorAll('[data-mode]').forEach(function (b) { b.addEventListener('click', function () { M.setMode(b.getAttribute('data-mode')); }); });
    el.querySelectorAll('[data-clear-local]').forEach(function (b) { b.addEventListener('click', function () {
      if (!window.confirm('清空本地量表草稿、脚本与品牌设置？')) return;
      M.clearBrief(); safeDel('lf.brand.v1'); LF.toast({ type: 'ok', msg: '已清空本地数据' }); location.reload();
    }); });
    el.querySelectorAll('[data-reset-survey]').forEach(function (b) { b.addEventListener('click', function () { M.clearBrief(); location.hash = '#/survey?welcome=1'; location.reload(); }); });
  };

  // try to adopt product-infoarch mode.js if present later
  M.adoptExternal = function (ext) {
    if (!ext || typeof ext !== 'object') return;
    if (ext.state) M.state = Object.assign(M.state, ext.state);
    if (typeof ext.isProvider === 'function') M.isProvider = ext.isProvider.bind(ext);
    if (typeof ext.applyTheme === 'function') M.applyThemeExternal = ext.applyTheme.bind(ext);
  };
})();
