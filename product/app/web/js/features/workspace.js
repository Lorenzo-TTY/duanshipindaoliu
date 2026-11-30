/* =============================================================================
   LIVEFLOW Quant Studio · 项目工作区前端模块（features/workspace.js）
   -----------------------------------------------------------------------------
   功能：类似 DSH 的项目文件夹体验
   - 项目创建/切换/重命名/删除；左侧多级项目树（展开/折叠/筛选/右键菜单/状态徽标/进度）
   - 拖拽文件或整个文件夹导入（webkitGetAsEntry 递归，webkitdirectory 兜底），
     保留相对路径、上传进度、失败重试、同内容去重
   - 批量分析（后台队列）进度面板：当前项/阶段/逐项状态/取消/重试失败项
   - 分析结果：派发 `lf:workspace:result`（可被前端 L1-L6 结果工作区接管），
     未被接管时用内置轻量结果视图兜底
   - 空/错/加载三态、键盘可访问、prefers-reduced-motion 降级

   依赖：零外部依赖（纯原生 JS，直接 fetch）；可选使用宿主全局
   LF.toast / LF.modal / LF.drawer / LF.navigate（缺失时内部兜底）。

   接入（product-frontend）：index.html 加
     <link rel="stylesheet" href="css/workspace.css">
     <script src="js/features/workspace.js"></script>   <!-- pages/*.js 之后、app.js 之前 -->
   路由 #/workspace 由本模块自动注册 `LF.pages.workspace = { render(ctx) }`。
   ========================================================================== */
(function () {
  'use strict';

  var LF = (window.LF = window.LF || {});
  LF.pages = LF.pages || {};
  var ws = (LF.workspace = LF.workspace || {});
  var VERSION = '1.0.0';
  ws.version = VERSION;

  /* ======================================================================== */
  /* 配置                                                                      */
  /* ======================================================================== */
  var CFG = {
    requestTimeout: 20000,
    analyzeTimeout: 60000,
    uploadTimeout: 900000,
    pollMs: 1100,
    uploadConcurrency: 2,
    maxFileMB: 300,
    videosTimeout: 15000,
    indexTimeout: 240000,
    allowedExts: ['.mp4', '.mov', '.m4v', '.webm', '.avi', '.txt', '.srt', '.json',
      '.jpg', '.jpeg', '.png', '.webp', '.zip'],
    videoExts: ['.mp4', '.mov', '.m4v', '.webm', '.avi'],
    textExts: ['.txt', '.srt'],
    imageExts: ['.jpg', '.jpeg', '.png', '.webp'],
    storageKey: 'lf.workspace.v1',
    maxTreeDepth: 12
  };
  ws.CFG = CFG;
  ws.onOpenResult = null;   // 宿主可设置回调（同 lf:workspace:result 事件）

  /* ======================================================================== */
  /* 状态                                                                      */
  /* ======================================================================== */
  var state = {
    mounted: false,
    ctx: {},
    apiOnline: null,
    projects: [],
    projectsLoading: false,
    projectsLoadingAt: 0,
    projectsError: null,
    projectId: null,
    project: null,
    tree: null,
    treeLoading: false,
    treeError: null,
    expanded: {},
    filter: '',
    selectedPath: null,
    job: null,
    jobId: null,
    jobError: null,
    jobVisible: true,
    upload: {
      queue: [], active: 0, running: false, current: null,
      total: 0, done: 0, failed: 0, duplicate: 0, skipped: 0,
      skippedList: [], errors: [], xhrs: [], cancelRequested: false,
      hideTimer: null, visible: false
    },
    result: null,
    resultPath: null,
    resultLoading: false,
    resultError: null,
    resultHandled: false,
    textPreviewToken: 0,
    pollTimer: null,
    lastProjectFromCtx: null,
    // Round4 客户版：customer（默认，浅色美妆）/ provider（服务商内部，深色）
    mode: 'customer',
    theme: 'light',
    briefStatus: null,
    modeBound: false,
    scriptVideos: [],
    scriptVideosLoading: false,
    scriptSaving: false,
    // Round6 视频库（我的视频）：列表来自 GET /api/projects/{pid}/videos（不可用时从 tree 兜底）
    videos: [],
    videosProjectId: null,
    videosLoading: false,
    videosError: null,
    videosSource: 'none',
    videosStats: null,
    videoIndex: {},
    player: null,
    videoUploadHinted: false,
    // Round7 素材索引：展开态 / 索引详情缓存 / 加载与错误 / API 可用性
    indexExpanded: {},
    indexCache: {},
    indexLoading: {},
    indexErrors: {},
    indexApiAvailable: null,
    indexPollTimers: {},
    // R8：删除 tombstone（后端列表短暂滞后时不把已删视频重新显示；同时按 id/path 兜底）
    deletedVideoIds: {},
    deletedVideoPaths: {},
    deletedVideoNames: {}
  };
  ws.state = state;

  /* ======================================================================== */
  /* 基础工具                                                                  */
  /* ======================================================================== */
  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  }
  function attr(value) { return esc(value); }
  function num(value, digits) {
    var n = Number(value);
    if (!isFinite(n)) return '—';
    return n.toFixed(digits == null ? 1 : digits).replace(/\.0+$/, '');
  }
  function normScore(value) {
    var n = Number(value);
    if (!isFinite(n)) return null;
    return Math.abs(n) <= 1.5 ? n * 100 : n;
  }
  function tierText(tier) {
    var value = String(tier == null ? '' : tier).trim();
    if (!value || /^(na|n\/a|none|null|-|—)$/i.test(value)) return '';
    return value;
  }
  function fmtBytes(bytes) {
    var n = Number(bytes) || 0;
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(n < 10 * 1024 ? 1 : 0) + ' KB';
    if (n < 1024 * 1024 * 1024) return (n / 1048576).toFixed(1) + ' MB';
    return (n / 1073741824).toFixed(2) + ' GB';
  }
  function timeLabel(iso) {
    if (!iso) return '';
    var date = new Date(iso);
    if (isNaN(date.getTime())) return String(iso);
    var diff = (Date.now() - date.getTime()) / 1000;
    if (diff < 60) return '刚刚';
    if (diff < 3600) return Math.floor(diff / 60) + ' 分钟前';
    if (diff < 86400) return Math.floor(diff / 3600) + ' 小时前';
    return (date.getMonth() + 1) + '/' + date.getDate() + ' ' +
      ('0' + date.getHours()).slice(-2) + ':' + ('0' + date.getMinutes()).slice(-2);
  }
  function debounce(fn, wait) {
    var timer = null;
    return function () {
      var self = this, args = arguments;
      clearTimeout(timer);
      timer = setTimeout(function () { fn.apply(self, args); }, wait);
    };
  }
  function extOf(name) {
    var match = String(name || '').match(/\.[^.\\/]+$/);
    return match ? match[0].toLowerCase() : '';
  }
  function isVideo(name) { return CFG.videoExts.indexOf(extOf(name)) >= 0; }
  function isImage(name) { return CFG.imageExts.indexOf(extOf(name)) >= 0; }
  function isText(name) { return CFG.textExts.indexOf(extOf(name)) >= 0; }
  function q(root, sel) { return root ? root.querySelector(sel) : null; }
  function qa(root, sel) { return root ? Array.prototype.slice.call(root.querySelectorAll(sel)) : []; }
  function flatten(groups) {
    var out = [];
    (groups || []).forEach(function (group) {
      if (Array.isArray(group)) out = out.concat(group);
    });
    return out;
  }
  function findNode(node, path) {
    if (!node) return null;
    if (node.path === path) return node;
    var children = node.children || [];
    for (var i = 0; i < children.length; i++) {
      var hit = findNode(children[i], path);
      if (hit) return hit;
    }
    return null;
  }
  function descendantTargets(node) {
    var out = [];
    (function walk(current) {
      (current.children || []).forEach(function (child) {
        if (child.type === 'dir') { walk(child); return; }
        var kind = child.kind;
        if (kind === 'video' || (kind === 'text' && child.role !== 'transcript')) {
          out.push(child.path);
        }
      });
    })(node || {});
    return out;
  }
  function collectTargetsInTree() {
    var root = state.tree && state.tree.root;
    return root ? descendantTargets(root) : [];
  }

  /* ======================================================================== */
  /* Round4：客户 / 服务商 双模式 + 浅色美妆主题                                */
  /*   provider：?provider=1 / LF.mode.isProvider() / html[data-lf-mode]        */
  /*   customer：默认；浅色主题（html[data-theme=light] / LF 未设时默认）        */
  /* ======================================================================== */
  function detectMode() {
    try {
      if (window.LF && LF.mode) {
        if (typeof LF.mode.isProvider === 'function') {
          return LF.mode.isProvider() ? 'provider' : 'customer';
        }
        if (typeof LF.mode.mode === 'string') {
          return LF.mode.mode === 'provider' ? 'provider' : 'customer';
        }
      }
    } catch (e) { /* ignore */ }
    var html = document.documentElement;
    var attrMode = html.getAttribute('data-lf-mode') || html.getAttribute('data-mode') || '';
    if (attrMode) return attrMode === 'provider' ? 'provider' : 'customer';
    try {
      var search = new URLSearchParams(location.search || '');
      if (search.get('provider') === '1') return 'provider';
    } catch (e) { /* ignore */ }
    if ((location.hash || '').indexOf('#/provider') === 0) return 'provider';
    return 'customer';
  }
  function detectTheme() {
    var html = document.documentElement;
    var attr = html.getAttribute('data-theme') || html.getAttribute('data-lf-theme') || '';
    if (attr === 'light' || attr === 'beauty') return 'light';
    if (attr === 'dark' || html.classList.contains('provider-theme')) return 'dark';
    return state.mode === 'provider' ? 'dark' : 'light';
  }
  function isProviderMode() { return state.mode === 'provider'; }
  function syncMode() {
    var next = detectMode();
    var changed = next !== state.mode;
    state.mode = next;
    state.theme = detectTheme();
    try {
      if (window.LF && LF.mode && typeof LF.mode.getBriefStatus === 'function') {
        state.briefStatus = LF.mode.getBriefStatus();
      }
    } catch (e) { /* ignore */ }
    var page = document.querySelector('.ws-page');
    if (page) {
      page.classList.toggle('ws-mode-customer', next === 'customer');
      page.classList.toggle('ws-mode-provider', next === 'provider');
    }
    var body = document.body;
    if (body) {
      body.classList.toggle('ws-customer-mode', next === 'customer');
      body.classList.toggle('ws-provider-mode', next === 'provider');
    }
    return changed;
  }
  function bindModeEvents() {
    if (state.modeBound) return;
    state.modeBound = true;
    document.addEventListener('lf:mode:change', function () {
      var changed = syncMode();
      renderAll('mode');
      if (changed) loadProjects({ silent: true });
    });
    try {
      var observer = new MutationObserver(function () {
        if (syncMode()) renderAll('mode');
      });
      observer.observe(document.documentElement,
        { attributes: true, attributeFilter: ['data-lf-mode', 'data-theme', 'data-lf-theme', 'class'] });
    } catch (e) { /* ignore */ }
  }
  function briefGateHtml() {
    if (isProviderMode()) return '';
    var status = state.briefStatus;
    if (status === 'complete') return '';
    var draft = status === 'draft';
    return '<div class="ws-brief-gate" role="note">' +
      '<span class="ws-brief-ico">' + icon('spark', 18) + '</span>' +
      '<div class="ws-brief-text"><b>' +
      (draft ? '继续填写本次推广信息' : '先填写本次推广信息，生成可照拍脚本') +
      '</b><span>8 个问题 · 约 2 分钟，填完就能拿到照着拍的脚本</span></div>' +
      '<a class="ws-btn primary" href="#/survey">' + (draft ? '继续填写' : '开始填写') + '</a></div>';
  }
  function copyText() {
    if (isProviderMode()) {
      return {
        pageTitle: '项目工作区',
        pageKicker: 'PROJECTS',
        pageSub: '像 DSH 一样管理项目文件夹：拖入整个文件夹、多级目录原样保留、批量分析进度可视。',
        treeTitle: '项目',
        analyzeAll: '分析全部',
        emptyTitle: '把视频文件夹拖到这里',
        emptyDesc: '支持：' + CFG.videoExts.join(' ') + ' 视频；' + CFG.textExts.join(' ') +
          ' 文案；.json 特征；.jpg/.png 关键帧/封面。多级目录会原样保留。',
        emptyTip: '也可以把整个文件夹拖进左侧项目树或本区域',
        jobTitle: '批量分析',
        dataNote: '数据保存在本机 userdata/projects',
        recentTitle: '最近文件'
      };
    }
    return {
      pageTitle: '我的视频',
      pageKicker: 'MY VIDEOS',
      pageSub: '按脚本文案拍完，直接拖进来；自动拆解、评分，并告诉你哪里还能改。',
      treeTitle: '我的视频',
      analyzeAll: '分析全部视频',
      emptyTitle: '把拍好的视频拖进来',
      emptyDesc: '支持 mp4/mov 视频与 txt/srt 口播文案；一次拖多个文件或整个文件夹都行，会自动保留子目录。',
      emptyTip: '还没有脚本？也可以先去「生成脚本」，按脚本拍完再上传。',
      jobTitle: '分析进度',
      dataNote: '视频保存在本机，只有你能看到',
      recentTitle: '最近的视频'
    };
  }
  function providerBadgeHtml() {
    if (!isProviderMode()) return '';
    return '<span class="ws-provider-badge" title="当前为服务商内部模式">服务商模式</span>';
  }

  /* ---------------- 图标（内联 SVG，零外部资源） ---------------- */
  var ICONS = {
    folder: 'M1.8 3.6h4.1l1.3 1.7h7v8.1H1.8z',
    folderOpen: 'M1.8 3.6h4.1l1.3 1.7h7l-1.7 8.1H1.8z',
    file: 'M4 1.8h5.2L12.3 5v9.2H4z',
    video: 'M2.2 4.1h7.6v7.8H2.2zM10.6 6.2l3.2-1.8v7.2l-3.2-1.8z',
    text: 'M3.2 2.2h9.6v11.6H3.2zM5.4 5.4h5.2M5.4 8h5.2M5.4 10.6h3.4',
    image: 'M2.2 3h11.6v10H2.2zM5.3 7.2a1.2 1.2 0 100-2.4 1.2 1.2 0 000 2.4zM3 12l3.6-3.6 2.4 2.4 1.9-1.9L13.6 12',
    json: 'M5.4 2.2c-1.8 0-1.8 1.9-1.8 5.8s0 5.8 1.8 5.8M10.6 2.2c1.8 0 1.8 1.9 1.8 5.8s0 5.8-1.8 5.8M6.2 8h3.6',
    chevron: 'M6.2 4.2l4 3.8-4 3.8',
    plus: 'M8 3.2v9.6M3.2 8h9.6',
    refresh: 'M13 8a5 5 0 11-1.5-3.6M13.2 2.2v3.8H9.4',
    upload: 'M8 11.4V3M4.6 6.4L8 3l3.4 3.4M2.8 13.2h10.4',
    download: 'M8 3v8.4M4.6 8L8 11.4 11.4 8M2.8 13.2h10.4',
    trash: 'M2.8 4.6h10.4M5.4 4.6V2.4h5.2v2.2M4.2 4.6l.7 9h6.2l.7-9',
    edit: 'M2.8 13.2h2.2L12.2 6l-2.2-2.2L2.8 11zM9.4 3l2.2 2.2',
    more: 'M3.6 8h.02M8 8h.02M12.4 8h.02',
    close: 'M4 4l8 8M12 4l-8 8',
    check: 'M3 8.4l3 3 7-7',
    alert: 'M8 1.8L1.6 14h12.8zM8 5.8v4M8 11.4v.6',
    play: 'M5 3.4v9.2l7.6-4.6z',
    analyze: 'M8 1.6l1.5 4.3L13.8 7.4l-4.3 1.5L8 13.2 6.5 8.9 2.2 7.4l4.3-1.5z',
    spark: 'M8 1.6l1.5 4.3L13.8 7.4l-4.3 1.5L8 13.2 6.5 8.9 2.2 7.4l4.3-1.5z',
    camera: 'M2.2 5h2.5L6 3.2h4L11.3 5h2.5v8.2H2.2zM8 10.8a2.4 2.4 0 100-4.8 2.4 2.4 0 000 4.8z',
    script: 'M4 2.2h8v11.6H4zM6 5.2h4M6 8h4M6 10.8h2.5',
    uploadShot: 'M8 11.4V3M4.6 6.4L8 3l3.4 3.4M2.8 13.2h10.4',
    external: 'M6 3H3v10h10v-3M9.2 2.2h4.6v4.6M13.8 2.2L7.4 8.6',
    retry: 'M2.8 8a5.2 5.2 0 101.6-3.7M2.6 2.4v3.8h3.8',
    folderUp: 'M1.8 3.6h4.1l1.3 1.7h7v8.1H1.8zM8 12V7.4M6.3 9.1L8 7.4l1.7 1.7',
    search: 'M7 2.4a4.6 4.6 0 100 9.2 4.6 4.6 0 000-9.2zM10.4 10.4l3.2 3.2',
    grid: 'M2.4 2.4h4.4v4.4H2.4zM9.2 2.4h4.4v4.4H9.2zM2.4 9.2h4.4v4.4H2.4zM9.2 9.2h4.4v4.4H9.2z'
  };
  function icon(name, size) {
    var s = size || 15;
    var path = ICONS[name] || ICONS.file;
    return '<svg class="ws-ico" viewBox="0 0 16 16" width="' + s + '" height="' + s + '"' +
      ' fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"' +
      ' stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="' + path + '"/></svg>';
  }
  function kindIcon(kind) {
    return kind === 'video' ? 'video' : kind === 'text' ? 'text' : kind === 'image' ? 'image'
      : kind === 'json' ? 'json' : 'file';
  }

  /* ======================================================================== */
  /* UI 兜底：toast / modal / confirm / prompt / 右键菜单                       */
  /* ======================================================================== */
  function uiToast(type, title, msg) {
    if (LF.toast) {
      try { LF.toast({ type: type, title: title, msg: msg }); return; } catch (e) { /* fallthrough */ }
    }
    var wrap = document.getElementById('wsToastWrap');
    if (!wrap) {
      wrap = document.createElement('div');
      wrap.id = 'wsToastWrap';
      wrap.className = 'ws-toast-wrap';
      wrap.setAttribute('aria-live', 'polite');
      document.body.appendChild(wrap);
    }
    var node = document.createElement('div');
    node.className = 'ws-toast ' + (type || 'info');
    node.innerHTML = '<b>' + esc(title || '') + '</b>' + (msg ? '<span>' + esc(msg) + '</span>' : '');
    wrap.appendChild(node);
    setTimeout(function () {
      node.classList.add('hide');
      setTimeout(function () { node.remove(); }, 320);
    }, type === 'err' ? 5600 : 3600);
  }
  function uiModal(opts) {
    opts = opts || {};
    if (LF.modal && typeof LF.modal.open === 'function') {
      try { return LF.modal.open(opts); } catch (e) { /* fallthrough */ }
    }
    var root = document.getElementById('wsModalRoot');
    if (!root) {
      root = document.createElement('div');
      root.id = 'wsModalRoot';
      document.body.appendChild(root);
    }
    root.innerHTML = '';
    var wrap = document.createElement('div');
    wrap.className = 'ws-modal';
    wrap.innerHTML = '<div class="ws-modal-back" data-close="1"></div>' +
      '<div class="ws-modal-card" role="dialog" aria-modal="true" aria-label="' + attr(opts.title || '对话框') + '"' +
      (opts.width ? ' style="width:min(' + Number(opts.width) + 'px,94vw)"' : '') + '>' +
      '<div class="ws-modal-head"><b>' + esc(opts.title || '') + '</b>' +
      '<button class="ws-icon-btn" type="button" data-close="1" aria-label="关闭">' + icon('close') + '</button></div>' +
      '<div class="ws-modal-body" data-body="1">' + (opts.body || '') + '</div>' +
      (opts.footer ? '<div class="ws-modal-foot">' + opts.footer + '</div>' : '') + '</div>';
    root.appendChild(wrap);
    document.body.classList.add('ws-modal-open');
    function close() {
      root.innerHTML = '';
      document.body.classList.remove('ws-modal-open');
      document.removeEventListener('keydown', onKey);
    }
    function onKey(event) { if (event.key === 'Escape') close(); }
    wrap.addEventListener('click', function (event) {
      var closer = event.target.closest && event.target.closest('[data-close]');
      if (closer) close();
    });
    document.addEventListener('keydown', onKey);
    if (opts.onMount) { try { opts.onMount(wrap, close); } catch (e) { /* noop */ } }
    var focusable = wrap.querySelector('input,textarea,select,button');
    if (focusable) focusable.focus();
    return close;
  }
  function confirmDialog(opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      var settled = false;
      var close = uiModal({
        title: opts.title || '确认操作',
        body: '<div class="ws-modal-text">' + esc(opts.message || '') + '</div>' +
          (opts.hint ? '<div class="ws-modal-hint">' + esc(opts.hint) + '</div>' : ''),
        footer: '<button class="ws-btn" type="button" data-result="0">取消</button>' +
          '<button class="ws-btn ' + (opts.danger ? 'danger' : 'primary') + '" type="button" data-result="1">' +
          esc(opts.okText || '确认') + '</button>',
        onMount: function (wrap) {
          qa(wrap, '[data-result]').forEach(function (button) {
            button.addEventListener('click', function () {
              settled = true;
              var value = button.getAttribute('data-result') === '1';
              close();
              resolve(value);
            });
          });
        }
      });
      // 关闭（Esc/遮罩）视为取消
      var observer = new MutationObserver(function () {
        if (!settled && (!document.getElementById('wsModalRoot') || !q(document.getElementById('wsModalRoot'), '.ws-modal')) &&
          (!document.getElementById('modalRoot') || !q(document.getElementById('modalRoot'), '.modal'))) {
          observer.disconnect();
          settled = true;
          resolve(false);
        }
      });
      observer.observe(document.body, { childList: true, subtree: true });
    });
  }
  function promptDialog(opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      var settled = false;
      var close = uiModal({
        title: opts.title || '输入',
        body: '<label class="ws-field"><span>' + esc(opts.label || '名称') + '</span>' +
          '<input class="ws-input" data-ref="promptInput" type="text" value="' + attr(opts.value || '') + '"' +
          ' placeholder="' + attr(opts.placeholder || '') + '" maxlength="' + (opts.maxlength || 80) + '">' +
          (opts.hint ? '<em class="ws-hint">' + esc(opts.hint) + '</em>' : '') + '</label>',
        footer: '<button class="ws-btn" type="button" data-result="0">取消</button>' +
          '<button class="ws-btn primary" type="button" data-result="1">' + esc(opts.okText || '确定') + '</button>',
        onMount: function (wrap) {
          var input = q(wrap, '[data-ref="promptInput"]');
          function submit() {
            if (settled) return;
            var value = input ? String(input.value || '').trim() : '';
            settled = true;
            close();
            resolve(value ? value : null);
          }
          qa(wrap, '[data-result]').forEach(function (button) {
            button.addEventListener('click', function () {
              if (button.getAttribute('data-result') === '1') { submit(); return; }
              settled = true; close(); resolve(null);
            });
          });
          if (input) {
            input.addEventListener('keydown', function (event) {
              if (event.key === 'Enter') { event.preventDefault(); submit(); }
            });
            setTimeout(function () { try { input.focus(); input.select(); } catch (e) { /* noop */ } }, 30);
          }
        }
      });
      var observer = new MutationObserver(function () {
        if (!settled && (!document.getElementById('wsModalRoot') || !q(document.getElementById('wsModalRoot'), '.ws-modal')) &&
          (!document.getElementById('modalRoot') || !q(document.getElementById('modalRoot'), '.modal'))) {
          observer.disconnect();
          settled = true;
          resolve(null);
        }
      });
      observer.observe(document.body, { childList: true, subtree: true });
    });
  }
  var menuState = { close: null };
  function openMenu(x, y, items) {
    closeMenu();
    if (!items || !items.length) return;
    var menu = document.createElement('div');
    menu.className = 'ws-menu';
    menu.setAttribute('role', 'menu');
    menu.setAttribute('aria-label', '文件操作');
    var html = '';
    items.forEach(function (item, index) {
      if (item.separator) { html += '<div class="ws-menu-sep" role="separator"></div>'; return; }
      html += '<button class="ws-menu-item' + (item.danger ? ' danger' : '') + '" type="button"' +
        ' role="menuitem" data-menu-index="' + index + '"' + (item.disabled ? ' disabled' : '') + '>' +
        '<span class="ws-menu-ico">' + icon(item.icon || 'file', 14) + '</span>' +
        '<span class="ws-menu-txt">' + esc(item.label) + '</span>' +
        (item.hint ? '<span class="ws-menu-hint">' + esc(item.hint) + '</span>' : '') + '</button>';
    });
    menu.innerHTML = html;
    menu.style.visibility = 'hidden';
    document.body.appendChild(menu);
    var rect = menu.getBoundingClientRect();
    var left = Math.max(8, Math.min(x, window.innerWidth - rect.width - 10));
    var top = Math.max(8, Math.min(y, window.innerHeight - rect.height - 10));
    menu.style.left = left + 'px';
    menu.style.top = top + 'px';
    menu.style.visibility = '';
    function close() {
      menu.remove();
      document.removeEventListener('click', onDocClick, true);
      document.removeEventListener('keydown', onKey, true);
      menuState.close = null;
    }
    function onDocClick(event) {
      if (!menu.contains(event.target)) close();
    }
    function onKey(event) {
      if (event.key === 'Escape') { close(); return; }
      var buttons = qa(menu, '.ws-menu-item:not([disabled])');
      if (!buttons.length) return;
      var active = document.activeElement;
      var index = buttons.indexOf(active);
      if (event.key === 'ArrowDown') {
        event.preventDefault();
        buttons[(index + 1 + buttons.length) % buttons.length].focus();
      } else if (event.key === 'ArrowUp') {
        event.preventDefault();
        buttons[(index - 1 + buttons.length) % buttons.length].focus();
      } else if (event.key === 'Enter' && index >= 0) {
        event.preventDefault();
        buttons[index].click();
      }
    }
    menu.addEventListener('click', function (event) {
      var button = event.target.closest('.ws-menu-item');
      if (!button || button.disabled) return;
      var item = items[Number(button.getAttribute('data-menu-index'))];
      close();
      if (item && typeof item.action === 'function') {
        try { item.action(); } catch (e) { uiToast('err', '操作失败', e.message || String(e)); }
      }
    });
    document.addEventListener('click', onDocClick, true);
    document.addEventListener('keydown', onKey, true);
    setTimeout(function () {
      var first = q(menu, '.ws-menu-item:not([disabled])');
      if (first) first.focus();
    }, 10);
    menuState.close = close;
  }
  function closeMenu() {
    if (menuState.close) { try { menuState.close(); } catch (e) { /* noop */ } }
  }

  /* ======================================================================== */
  /* 本地存储                                                                  */
  /* ======================================================================== */
  function storeGet(key, fallback) {
    try {
      var raw = localStorage.getItem(CFG.storageKey);
      var data = raw ? JSON.parse(raw) : {};
      return data && Object.prototype.hasOwnProperty.call(data, key) ? data[key] : fallback;
    } catch (e) { return fallback; }
  }
  function storeSet(key, value) {
    try {
      var raw = localStorage.getItem(CFG.storageKey);
      var data = raw ? JSON.parse(raw) : {};
      data[key] = value;
      localStorage.setItem(CFG.storageKey, JSON.stringify(data));
    } catch (e) { /* noop */ }
  }
  function expandedStorageKey(pid) { return 'expanded:' + pid; }
  function loadExpanded(pid) {
    if (!pid) return {};
    var list = storeGet(expandedStorageKey(pid), []);
    var map = {};
    (Array.isArray(list) ? list : []).forEach(function (path) { map[path] = true; });
    return map;
  }
  function saveExpanded(pid) {
    if (!pid) return;
    storeSet(expandedStorageKey(pid), Object.keys(state.expanded));
  }

  /* ======================================================================== */
  /* HTTP 封装（直接 fetch，不依赖宿主 api.js）                                 */
  /* ======================================================================== */
  function makeError(code, message, nextSteps, status, payload) {
    var error = new Error(message || '请求失败');
    error.code = code || 'REQUEST_FAILED';
    error.next_steps = nextSteps || [];
    error.status = status || 0;
    error.payload = payload || null;
    return error;
  }
  function request(path, options) {
    options = options || {};
    var timeout = options.timeout || CFG.requestTimeout;
    var controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
    var timer = null;
    var init = {
      method: options.method || 'GET',
      headers: { 'Accept': 'application/json' },
      cache: 'no-store'
    };
    if (controller) init.signal = controller.signal;
    if (options.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(options.body);
    }
    var promise = fetch(path, init).then(function (response) {
      return response.text().then(function (text) {
        var payload = null;
        if (text) { try { payload = JSON.parse(text); } catch (e) { payload = null; } }
        if (!response.ok || (payload && payload.ok === false)) {
          throw makeError((payload && payload.code) || ('HTTP_' + response.status),
            (payload && payload.message) || ('HTTP ' + response.status),
            (payload && payload.next_steps) || [], response.status, payload);
        }
        if (payload && typeof payload === 'object' && 'ok' in payload && 'data' in payload) {
          return payload.data;
        }
        return payload;
      });
    }).catch(function (error) {
      if (error && error.code) throw error;
      if (error && error.name === 'AbortError') {
        throw makeError('TIMEOUT', '请求超时：' + path, ['确认本机服务已启动（start.bat）', '稍后重试']);
      }
      throw makeError('NETWORK_ERROR', '无法连接本机 API（' + path + '）',
        ['运行 start.bat 启动本地服务', '确认浏览器地址与端口一致', '我的视频需要本机后端服务']);
    });
    if (controller) {
      timer = setTimeout(function () { try { controller.abort(); } catch (e) { /* noop */ } }, timeout);
    }
    return promise.then(function (data) { clearTimeout(timer); return data; },
      function (error) { clearTimeout(timer); throw error; });
  }

  var api = {
    listProjects: function () { return request('/api/projects'); },
    createProject: function (body) { return request('/api/projects', { method: 'POST', body: body }); },
    getProject: function (pid) { return request('/api/projects/' + encodeURIComponent(pid)); },
    updateProject: function (pid, body) {
      return request('/api/projects/' + encodeURIComponent(pid), { method: 'POST', body: body });
    },
    deleteProject: function (pid) {
      return request('/api/projects/' + encodeURIComponent(pid), { method: 'DELETE' });
    },
    tree: function (pid) { return request('/api/projects/' + encodeURIComponent(pid) + '/tree'); },
    item: function (pid, path) {
      return request('/api/projects/' + encodeURIComponent(pid) + '/item?path=' + encodeURIComponent(path));
    },
    analyze: function (pid, body) {
      return request('/api/projects/' + encodeURIComponent(pid) + '/analyze',
        { method: 'POST', body: body || {}, timeout: CFG.analyzeTimeout });
    },
    job: function (jobId) { return request('/api/jobs/' + encodeURIComponent(jobId)); },
    jobs: function (pid, limit) {
      var query = '/api/jobs?limit=' + (limit || 10) + (pid ? '&project=' + encodeURIComponent(pid) : '');
      return request(query);
    },
    cancelJob: function (jobId) {
      return request('/api/jobs/' + encodeURIComponent(jobId) + '/cancel', { method: 'POST', body: {} });
    },
    retryJob: function (jobId) {
      return request('/api/jobs/' + encodeURIComponent(jobId) + '/retry', { method: 'POST', body: {} });
    },
    rename: function (pid, path, newName) {
      return request('/api/projects/' + encodeURIComponent(pid) + '/rename',
        { method: 'POST', body: { path: path, new_name: newName } });
    },
    deleteNode: function (pid, paths) {
      return request('/api/projects/' + encodeURIComponent(pid) + '/delete-node',
        { method: 'POST', body: { paths: paths } });
    },
    assetUrl: function (pid, path) {
      return '/api/projects/' + encodeURIComponent(pid) + '/asset?path=' +
        encodeURIComponent('videos/' + path);
    },
    workspaceInfo: function () { return request('/api/workspace', { timeout: 4000 }); },
    scriptVideos: function (pid, limit) {
      return request('/api/projects/' + encodeURIComponent(pid) + '/script-videos?limit=' +
        (limit || 50) + '&include_script=1');
    },
    saveScriptVideo: function (body) {
      var projectId = body && body.projectId;
      var path = projectId
        ? '/api/projects/' + encodeURIComponent(projectId) + '/script-videos'
        : '/api/workspace/script-videos';
      return request(path, { method: 'POST', body: body || {}, timeout: CFG.analyzeTimeout });
    },
    /* Round6：视频库（客户版「我的视频」列表 + 诊断 1:1） */
    videos: function (pid) {
      return request('/api/projects/' + encodeURIComponent(pid) + '/videos',
        { timeout: CFG.videosTimeout });
    },
    /** v3：跨项目聚合视频（首页「最近视频」用；每条含 project_id/project_name） */
    videosAll: function (limit) {
      var query = '/api/videos' + (limit ? ('?limit=' + encodeURIComponent(limit)) : '');
      return request(query, { timeout: CFG.videosTimeout });
    },
    /** R7：单视频素材索引（GET）与触发（POST） */
    videoIndex: function (videoId) {
      return request('/api/videos/' + encodeURIComponent(videoId) + '/index',
        { timeout: CFG.indexTimeout });
    },
    triggerVideoIndex: function (videoId, body) {
      return request('/api/videos/' + encodeURIComponent(videoId) + '/index',
        { method: 'POST', body: body || {}, timeout: CFG.indexTimeout });
    },
    /** R8：删除视频（后端删视频/分析/索引/诊断记录） */
    deleteVideo: function (videoId) {
      return request('/api/videos/' + encodeURIComponent(videoId),
        { method: 'DELETE', timeout: CFG.requestTimeout });
    },
    compare: function (videoId) {
      return request('/api/compare?video_id=' + encodeURIComponent(videoId),
        { timeout: CFG.requestTimeout });
    },
    diagnosis: function (videoId) {
      return request('/api/diagnosis?video_id=' + encodeURIComponent(videoId),
        { timeout: CFG.requestTimeout });
    }
  };
  ws.api = api;

  function uploadFile(pid, rel, file, overwrite, onProgress, options) {
    options = options || {};
    return new Promise(function (resolve, reject) {
      var xhr = new XMLHttpRequest();
      var url = '/api/projects/' + encodeURIComponent(pid) + '/files';
      xhr.open('POST', url, true);
      xhr.setRequestHeader('Content-Type', 'application/octet-stream');
      xhr.setRequestHeader('X-Rel-Path', encodeURIComponent(rel));
      if (overwrite) xhr.setRequestHeader('X-Overwrite', '1');
      if (options.scriptId) xhr.setRequestHeader('X-Script-Id', String(options.scriptId));
      if (options.autoAnalyze) xhr.setRequestHeader('X-Auto-Analyze', '1');
      xhr.timeout = CFG.uploadTimeout;
      if (xhr.upload) {
        xhr.upload.onprogress = function (event) {
          if (event.lengthComputable && onProgress) onProgress(event.loaded, event.total);
        };
      }
      xhr.onload = function () {
        var payload = null;
        try { payload = JSON.parse(xhr.responseText || '{}'); } catch (e) { payload = null; }
        if (xhr.status >= 200 && xhr.status < 300 && payload && payload.ok) {
          resolve(payload.data || {});
          return;
        }
        reject(makeError((payload && payload.code) || ('HTTP_' + xhr.status),
          (payload && payload.message) || ('HTTP ' + xhr.status),
          (payload && payload.next_steps) || [], xhr.status, payload));
      };
      xhr.onerror = function () {
        reject(makeError('NETWORK_ERROR', '上传失败：网络错误',
          ['确认本机服务已启动', '重试该文件'], 0, null));
      };
      xhr.ontimeout = function () {
        reject(makeError('UPLOAD_TIMEOUT', '上传超时：' + rel, ['重试该文件'], 0, null));
      };
      xhr.onabort = function () {
        reject(makeError('ABORTED', '上传已取消', [], 0, null));
      };
      state.upload.xhrs.push(xhr);
      function cleanup() {
        var index = state.upload.xhrs.indexOf(xhr);
        if (index >= 0) state.upload.xhrs.splice(index, 1);
      }
      xhr.addEventListener('loadend', cleanup);
      xhr.send(file);
    });
  }

  /* ======================================================================== */
  /* 组件挂载 / 更新                                                           */
  /* ======================================================================== */
  var mounts = [];
  function registerMount(kind, root, update, extra) {
    var record = { kind: kind, root: root, update: update, destroyed: false };
    if (extra) { for (var key in extra) { if (Object.prototype.hasOwnProperty.call(extra, key)) record[key] = extra[key]; } }
    mounts.push(record);
    return record;
  }
  function findMount(kind) {
    for (var i = mounts.length - 1; i >= 0; i--) {
      if (mounts[i].kind === kind && !mounts[i].destroyed) return mounts[i];
    }
    return null;
  }
  function renderAll(reason) {
    if (!state.mounted) return;
    // eslint-disable-next-line no-unused-vars
    var r = reason;
    mounts.forEach(function (record) {
      if (record.destroyed) return;
      try { record.update(); } catch (e) {
        if (window.console && console.warn) console.warn('[workspace] render error', e);
      }
    });
  }

  /* ======================================================================== */
  /* 数据加载                                                                  */
  /* ======================================================================== */
  function currentProject() {
    if (!state.projectId) return null;
    if (state.project && state.project.id === state.projectId) return state.project;
    for (var i = 0; i < state.projects.length; i++) {
      if (state.projects[i].id === state.projectId) { state.project = state.projects[i]; return state.project; }
    }
    return null;
  }
  function selectProject(pid, options) {
    options = options || {};
    if (!pid) {
      state.projectId = null; state.project = null; state.tree = null;
      renderAll('project'); return;
    }
    if (state.projectId === pid && state.tree && !options.force) { renderAll('project'); return; }
    state.projectId = pid;
    state.project = null;
    currentProject();
    state.tree = null; state.treeError = null; state.result = null; state.resultPath = null;
    state.selectedPath = null; state.job = null; state.jobId = null;
    state.scriptVideos = [];
    state.videos = [];
    state.videosProjectId = null;
    state.videosSource = 'none';
    state.videosStats = null;
    state.videoIndex = {};
    state.videosError = null;
    _mediaHydration = { done: {}, running: false };
    state.indexExpanded = {};
    state.indexCache = {};
    state.indexLoading = {};
    state.indexErrors = {};
    _autoIndexTriggered = {};
    state.deletedVideoPaths = {};
    state.deletedVideoNames = {};
    closeVideoPlayer();
    state.expanded = loadExpanded(pid);
    state.filter = '';
    var filterEl = findMount('sidebar') && q(findMount('sidebar').root, '[data-ref="treeFilter"]');
    if (filterEl) filterEl.value = '';
    storeSet('lastProject', pid);
    renderAll('project');
    loadTree(pid, { silent: options.silent });
    loadProjectJobs(pid);
  }
  function loadProjects(options) {
    options = options || {};
    state.projectsLoading = true;
    state.projectsError = null;
    if (!options.silent) renderAll('projects');
    api.listProjects().then(function (data) {
      state.apiOnline = true;
      state.projects = (data && data.projects) || [];
      state.projectsLoading = false;
      if (data && data.limits) {
        state.limits = data.limits;
        if (data.limits.max_upload_mb) CFG.maxFileMB = Number(data.limits.max_upload_mb) || CFG.maxFileMB;
        if (Array.isArray(data.limits.allowed_exts) && data.limits.allowed_exts.length) {
          CFG.allowedExts = data.limits.allowed_exts;
        }
      }
      var wanted = state.projectId || (state.ctx && state.ctx.project) || storeGet('lastProject', '');
      var exists = state.projects.some(function (project) { return project.id === wanted; });
      if (!exists) wanted = state.projects.length ? state.projects[0].id : null;
      if (wanted) selectProject(wanted, { silent: true });
      else { state.projectId = null; state.project = null; renderAll('projects'); }
      ensureCustomerDefaultProject();
      renderAll('projects');
    }).catch(function (error) {
      state.projectsLoading = false;
      state.projectsError = error;
      state.apiOnline = false;
      renderAll('projects');
    });
  }
  function loadTree(pid, options) {
    options = options || {};
    if (!pid) return;
    state.treeLoading = true;
    state.treeError = null;
    if (!options.silent) renderAll('tree');
    api.tree(pid).then(function (data) {
      if (pid !== state.projectId) return;   // 已切换项目
      state.tree = data;
      state.treeLoading = false;
      state.treeError = null;
      state.project = (data && data.project) || state.project;
      var deepPath = state.ctx && state.ctx.path;
      if (deepPath && !state.resultPath && state.result === null) {
        openResult(deepPath, { noHistory: true });
      }
      renderAll('tree');
      loadProjectJobs(pid);
      loadScriptVideos(pid);
      loadVideos(pid);
    }).catch(function (error) {
      if (pid !== state.projectId) return;
      state.treeLoading = false;
      state.treeError = error;
      renderAll('tree');
    });
  }
  function refreshTree() {
    if (!state.projectId) return;
    loadTree(state.projectId);
  }
  function refreshProjectStats() {
    if (!state.projectId) return;
    api.getProject(state.projectId).then(function (project) {
      state.project = project;
      var replaced = false;
      state.projects = state.projects.map(function (row) {
        if (row.id === project.id) { replaced = true; return project; }
        return row;
      });
      if (!replaced) state.projects.unshift(project);
      renderAll('project');
    }).catch(function () { /* 静默：统计刷新失败不影响主流程 */ });
    loadProjectJobs(state.projectId);
  }

  /* ======================================================================== */
  /* 页面 / 组件模板                                                           */
  /* ======================================================================== */
  var PAGE_TEMPLATE =
    '<div class="ws-page ws-mode-customer">' +
    '  <div class="page-head ws-page-head">' +
    '    <div>' +
    '      <div class="kicker" data-ref="pageKicker">MY VIDEOS</div>' +
    '      <h1 class="page-title"><span data-ref="pageTitle">我的视频</span>' +
    '        <span class="ws-head-chip" data-ref="headChip" hidden></span>' +
    '      </h1>' +
    '      <div class="page-sub" data-ref="pageSub">按脚本文案拍完，直接拖进来；自动拆解、评分，并告诉你哪里还能改。</div>' +
    '    </div>' +
    '    <div class="ws-head-actions">' +
    '      <button class="btn" type="button" data-act="goto-script" data-provider-only="1">' + icon('script', 14) +
    '        <span data-ref="gotoScriptLabel">生成脚本</span></button>' +
    '      <button class="btn" type="button" data-act="refresh-projects" title="刷新">' + icon('refresh', 14) + '刷新</button>' +
    '      <button class="btn btn-primary" type="button" data-act="new-project" data-provider-only="1">' + icon('plus', 14) + '新建项目</button>' +
    '    </div>' +
    '  </div>' +
    '  <div class="ws-brief-slot" data-ref="briefSlot"></div>' +
    '  <div class="ws-layout">' +
    '    <aside class="ws-side" data-ref="sideHost" aria-label="我的视频与文件树"></aside>' +
    '    <section class="ws-main" data-ref="mainHost" aria-label="我的视频内容"></section>' +
    '  </div>' +
    '</div>';

  function applyPageCopy() {
    var copy = copyText();
    var root = document.querySelector('.ws-page');
    if (!root) return;
    root.classList.toggle('ws-mode-customer', !isProviderMode());
    root.classList.toggle('ws-mode-provider', isProviderMode());
    var titleEl = q(root, '[data-ref="pageTitle"]');
    if (titleEl) titleEl.textContent = copy.pageTitle;
    var kickerEl = q(root, '[data-ref="pageKicker"]');
    if (kickerEl) kickerEl.textContent = copy.pageKicker;
    var subEl = q(root, '[data-ref="pageSub"]');
    if (subEl) subEl.textContent = copy.pageSub;
    var gotoEl = q(root, '[data-ref="gotoScriptLabel"]');
    if (gotoEl) gotoEl.textContent = isProviderMode() ? '脚本工作台' : '生成脚本';
    var briefSlot = q(root, '[data-ref="briefSlot"]');
    // Round6：取消首启强制量表（v3 IA §1），我的视频页不再重复展示"先填推广信息"横幅；
    // 「去填量表」保留为空状态/首页的次级入口。
    if (briefSlot) briefSlot.innerHTML = '';
    applyProviderOnly(root);
  }

  function mountPage(container, ctx) {
    state.ctx = (ctx && ctx.params) || {};
    state.mounted = true;
    mounts = [];
    closeMenu();
    closeVideoPlayer();
    syncMode();
    bindModeEvents();
    // 路由带 ?project= 时以 URL 为准（页面间/项目间切换不能沿用上次 state.projectId）
    var requestedProject = state.ctx && state.ctx.project;
    if (requestedProject && requestedProject !== state.projectId) {
      state.projectId = null;
      state.project = null;
      state.tree = null;
      state.videos = [];
      state.videosProjectId = null;
      state.videoIndex = {};
      state.videosSource = 'none';
      state.scriptVideos = [];
      _mediaHydration = { done: {}, running: false };
      state.indexExpanded = {};
      state.indexCache = {};
      state.indexLoading = {};
      state.indexErrors = {};
      _autoIndexTriggered = {};
      state.deletedVideoPaths = {};
      state.deletedVideoNames = {};
    }
    container.innerHTML = PAGE_TEMPLATE;
    var root = q(container, '.ws-page');
    var sideHost = q(root, '[data-ref="sideHost"]');
    var mainHost = q(root, '[data-ref="mainHost"]');
    mountSidebar(sideHost, { page: true });
    mountMain(mainHost, { page: true });
    bindPageRoot(root);
    applyPageCopy();
    if (requestedProject) {
      // URL 指定项目：项目列表已缓存则直接切；否则重新拉列表（loadProjects 内部会选中 ctx.project）
      var known = false;
      for (var i = 0; i < state.projects.length; i++) {
        if (state.projects[i].id === requestedProject) { known = true; break; }
      }
      if (known) selectProject(requestedProject, { silent: true });
      else loadProjects();
    } else if (!state.projectsLoading && !state.projects.length && state.apiOnline === null) {
      loadProjects();
    } else {
      renderAll('mount');
      if (state.projectId) {
        loadProjectJobs(state.projectId);
        if (!state.videos.length) loadVideos(state.projectId, { silent: true });
      }
    }
    ws.lastRoot = root;
    return root;
  }

  function bindPageRoot(root) {
    root.addEventListener('click', function (event) {
      var actionEl = event.target.closest && event.target.closest('[data-act]');
      if (!actionEl) return;
      var act = actionEl.getAttribute('data-act');
      if (act === 'new-project') { event.preventDefault(); openNewProject(); }
      else if (act === 'refresh-projects') { event.preventDefault(); loadProjects(); }
      else if (act === 'goto-script') {
        event.preventDefault();
        try {
          var mode = window.LF && LF.mode;
          if (mode && typeof mode.goto === 'function') { mode.goto('survey'); return; }
        } catch (e) { /* ignore */ }
        location.hash = '#/survey';
      }
    });
    root.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') closeMenu();
    });
    applyProviderOnly(root);
  }

  /* ------------------------------- 侧栏 ---------------------------------- */
  var SIDEBAR_TEMPLATE =
    '<div class="ws-side-inner">' +
    '  <div class="ws-side-head">' +
    '    <div class="ws-side-title"><span data-ref="sideTitle">我的视频</span>' +
    '      <span class="ws-count" data-ref="projectCount">0</span>' +
    '    </div>' +
    '    <div class="ws-side-tools">' +
    '      <button class="ws-icon-btn" type="button" data-act="new-project" data-provider-only="1" title="新建项目" aria-label="新建项目">' + icon('plus') + '</button>' +
    '      <button class="ws-icon-btn" type="button" data-act="refresh-tree" title="刷新文件树" aria-label="刷新文件树">' + icon('refresh') + '</button>' +
    '    </div>' +
    '  </div>' +
    '  <div class="ws-project-row" data-ref="projectRow">' +
    '    <select class="ws-select" data-ref="projectSelect" aria-label="切换项目"></select>' +
    '    <button class="ws-icon-btn" type="button" data-act="rename-project" data-provider-only="1" title="重命名当前项目" aria-label="重命名当前项目">' + icon('edit') + '</button>' +
    '    <button class="ws-icon-btn danger" type="button" data-act="delete-project" data-provider-only="1" title="删除当前项目" aria-label="删除当前项目">' + icon('trash') + '</button>' +
    '  </div>' +
    '  <div class="ws-filter-row">' +
    '    <span class="ws-filter-ico">' + icon('search', 13) + '</span>' +
    '    <input class="ws-input ws-filter" data-ref="treeFilter" type="search" placeholder="筛选文件…" aria-label="筛选文件">' +
    '  </div>' +
    '  <div class="ws-tree-wrap" data-ref="treeWrap">' +
    '    <div class="ws-tree" data-ref="tree" role="tree" aria-label="我的视频文件树" aria-multiselectable="false"></div>' +
    '  </div>' +
    '  <div class="ws-side-drop" data-ref="sideDrop" role="button" tabindex="0" aria-label="拖入文件或文件夹导入">' +
    '    <span class="ws-drop-ico">' + icon('folderUp', 18) + '</span>' +
    '    <span><b data-ref="dropTitle">拖入文件 / 整个文件夹</b><em data-ref="dropSub">多级目录会原样保留</em></span>' +
    '  </div>' +
    '  <div class="ws-side-foot" data-ref="sideFoot"></div>' +
    '  <input class="ws-hidden-input" data-ref="sideFileInput" type="file" multiple tabindex="-1" aria-hidden="true">' +
    '</div>';

  function mountSidebar(container, options) {
    if (!container) return null;
    container.innerHTML = SIDEBAR_TEMPLATE;
    var root = q(container, '.ws-side-inner') || container;
    var record = registerMount('sidebar', root, updateSidebar);
    record.options = options || {};
    bindSidebar(root);
    updateSidebar();
    return root;
  }
  function updateSidebar() {
    var record = findMount('sidebar');
    if (!record) return;
    var root = record.root;
    var copy = copyText();
    var selectEl = q(root, '[data-ref="projectSelect"]');
    var countEl = q(root, '[data-ref="projectCount"]');
    var treeEl = q(root, '[data-ref="tree"]');
    var footEl = q(root, '[data-ref="sideFoot"]');
    var filterEl = q(root, '[data-ref="treeFilter"]');
    var titleEl = q(root, '[data-ref="sideTitle"]');
    var dropTitle = q(root, '[data-ref="dropTitle"]');
    var dropSub = q(root, '[data-ref="dropSub"]');
    var projectRow = q(root, '[data-ref="projectRow"]');
    var project = currentProject();
    if (titleEl) titleEl.textContent = copy.treeTitle;
    if (dropTitle) dropTitle.textContent = isProviderMode() ? '拖入文件 / 整个文件夹' : '拖入拍好的视频';
    if (dropSub) dropSub.textContent = isProviderMode() ? '多级目录会原样保留' : '支持整个文件夹，自动整理';
    applyProviderOnly(root);
    if (countEl) countEl.textContent = String(state.projects.length || 0);
    if (projectRow) {
      // 客户版只有一个默认视频库时不需要切换器；provider 始终显示
      projectRow.hidden = !isProviderMode() && state.projects.length <= 1;
    }
    if (selectEl) {
      var optionsHtml = '';
      if (state.projectsError) {
        optionsHtml = '<option value="">（未连接）</option>';
      } else if (state.projectsLoading && !state.projects.length) {
        optionsHtml = '<option value="">正在加载…</option>';
      } else if (!state.projects.length) {
        optionsHtml = '<option value="">' + (isProviderMode() ? '暂无项目，点击 + 新建' : '还没有视频') + '</option>';
      } else {
        state.projects.forEach(function (row) {
          optionsHtml += '<option value="' + attr(row.id) + '"' +
            (row.id === state.projectId ? ' selected' : '') + '>' +
            esc(row.name || row.id) + '（' + ((row.stats && row.stats.files) || 0) + ' 个文件）</option>';
        });
      }
      selectEl.innerHTML = optionsHtml;
      selectEl.disabled = !state.projects.length;
    }
    if (filterEl && filterEl.value !== state.filter) filterEl.value = state.filter;
    if (treeEl) treeEl.innerHTML = treeHtml();
    var headChip = q(document, '[data-ref="headChip"]');
    if (headChip) {
      if (project && isProviderMode()) {
        headChip.hidden = false;
        headChip.innerHTML = '<i class="ws-chip-dot ' + (state.apiOnline ? 'ok' : 'off') + '"></i>' +
          esc(project.name || project.id) + providerBadgeHtml();
      } else {
        // 客户版「我的视频」页标题已足够，避免重复项目名/内部信息
        headChip.hidden = true;
        headChip.innerHTML = '';
      }
    }
    if (footEl) {
      var stats = (state.tree && state.tree.stats) || (project && project.stats) || {};
      var running = state.job && (state.job.status === 'pending' || state.job.status === 'running');
      var errorHint = isProviderMode() ? '⚠ 本机 API 未连接' : '⚠ 服务未就绪';
      footEl.innerHTML =
        '<div class="ws-foot-row"><span>' + (isProviderMode() ? '文件' : '我的素材') + '</span><b>' +
        num(stats.files || 0, 0) + '</b></div>' +
        '<div class="ws-foot-row"><span>' + (isProviderMode() ? '视频' : '我的视频') + '</span><b>' +
        num(stats.videos || 0, 0) + '</b></div>' +
        '<div class="ws-foot-row"><span>已分析</span><b class="ok">' + num(stats.analyzed || 0, 0) + '</b></div>' +
        (stats.failed ? '<div class="ws-foot-row"><span>待重试</span><b class="bad">' + num(stats.failed, 0) + '</b></div>' : '') +
        (running ? '<div class="ws-foot-row"><span>分析中</span><b class="warn">' +
          Math.round((state.job.progress || 0) * 100) + '%</b></div>' : '') +
        '<div class="ws-foot-hint" title="' + attr(state.apiOnline === false ? errorHint : copy.dataNote) + '">' +
        (state.apiOnline === false ? errorHint : copy.dataNote) + '</div>';
    }
  }

  /** 客户模式下隐藏内部信息元素（与 mode.js/CSS 兜底互为补充）。 */
  function applyProviderOnly(root) {
    qa(root, '[data-provider-only]').forEach(function (el) {
      el.hidden = !isProviderMode();
    });
  }

  function bindSidebar(root) {
    root.addEventListener('click', function (event) {
      var actionEl = event.target.closest && event.target.closest('[data-act]');
      if (actionEl) {
        var act = actionEl.getAttribute('data-act');
        if (act === 'new-project') { event.preventDefault(); openNewProject(); return; }
        if (act === 'refresh-tree') { event.preventDefault(); refreshTree(); return; }
        if (act === 'rename-project') { event.preventDefault(); openRenameProject(); return; }
        if (act === 'delete-project') { event.preventDefault(); confirmDeleteProject(); return; }
        if (act === 'row-menu') {
          event.preventDefault(); event.stopPropagation();
          var row = actionEl.closest('.ws-row');
          if (row) {
            var rect = actionEl.getBoundingClientRect();
            showRowMenu(row.getAttribute('data-path'), rect.right, rect.bottom + 4);
          }
          return;
        }
      }
      var rowEl = event.target.closest && event.target.closest('.ws-row');
      if (rowEl) {
        event.preventDefault();
        var path = rowEl.getAttribute('data-path');
        var node = state.tree ? findNode(state.tree.root, path) : null;
        if (node && node.type === 'dir') { toggleDir(node); }
        else if (node) { selectFile(path); }
      }
    });
    root.addEventListener('change', function (event) {
      if (event.target.matches && event.target.matches('[data-ref="projectSelect"]')) {
        selectProject(event.target.value);
      }
    });
    root.addEventListener('input', debounce(function (event) {
      if (event.target.matches && event.target.matches('[data-ref="treeFilter"]')) {
        state.filter = String(event.target.value || '');
        updateSidebar();
      }
    }, 150), true);
    root.addEventListener('contextmenu', function (event) {
      var rowEl = event.target.closest && event.target.closest('.ws-row');
      if (!rowEl) return;
      event.preventDefault();
      showRowMenu(rowEl.getAttribute('data-path'), event.clientX, event.clientY);
    });
    root.addEventListener('keydown', onTreeKeydown);
    // 拖拽导入（侧栏区域）
    bindDropZone(root, function () { return state.projectId; });
    var dropEl = q(root, '[data-ref="sideDrop"]');
    if (dropEl) {
      dropEl.addEventListener('click', function () { if (state.projectId) openFilePicker(false); else openNewProject(); });
      dropEl.addEventListener('keydown', function (event) {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          if (state.projectId) openFilePicker(false); else openNewProject();
        }
      });
    }
    var input = q(root, '[data-ref="sideFileInput"]');
    if (input) {
      input.addEventListener('change', function () {
        var entries = entriesFromFileList(input.files);
        input.value = '';
        if (entries.length) startUpload(entries);
      });
    }
  }

  function onTreeKeydown(event) {
    var rowEl = event.target.closest && event.target.closest('.ws-row');
    if (!rowEl || !event.target.closest('.ws-tree')) return;
    var rows = qa(findMount('sidebar') ? findMount('sidebar').root : null, '.ws-row')
      .filter(function (row) { return row.offsetParent !== null; });
    var index = rows.indexOf(rowEl);
    var node = state.tree ? findNode(state.tree.root, rowEl.getAttribute('data-path')) : null;
    if (!node) return;
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      if (node.type === 'dir') toggleDir(node); else selectFile(node.path);
      return;
    }
    if (event.key === 'ContextMenu' || (event.shiftKey && event.key === 'F10')) {
      event.preventDefault();
      var rect = rowEl.getBoundingClientRect();
      showRowMenu(node.path, rect.left + 12, rect.top + 12);
      return;
    }
    if (event.key === 'ArrowRight') {
      event.preventDefault();
      if (node.type === 'dir') {
        if (!state.expanded[node.path]) { state.expanded[node.path] = true; saveExpanded(state.projectId); updateSidebar(); }
        else {
          var child = qa(rowEl.parentNode, '.ws-row')[0];
          if (child) child.focus();
        }
      }
      return;
    }
    if (event.key === 'ArrowLeft') {
      event.preventDefault();
      if (node.type === 'dir' && state.expanded[node.path]) {
        state.expanded[node.path] = false;
        saveExpanded(state.projectId);
        updateSidebar();
        focusRow(node.path);
      } else {
        var parentEl = rowEl.parentNode && rowEl.parentNode.closest && rowEl.parentNode.closest('[data-dir-path]');
        if (parentEl) focusRow(parentEl.getAttribute('data-dir-path'));
      }
      return;
    }
    if (event.key === 'ArrowDown' && index < rows.length - 1) { event.preventDefault(); rows[index + 1].focus(); }
    if (event.key === 'ArrowUp' && index > 0) { event.preventDefault(); rows[index - 1].focus(); }
    if (event.key === 'Home') { event.preventDefault(); if (rows[0]) rows[0].focus(); }
    if (event.key === 'End') { event.preventDefault(); if (rows.length) rows[rows.length - 1].focus(); }
  }
  function focusRow(path) {
    var record = findMount('sidebar');
    if (!record) return;
    var el = q(record.root, '.ws-row[data-path="' + String(path).replace(/["\\]/g, '\\$&') + '"]');
    if (el) { el.focus(); el.scrollIntoView({ block: 'nearest' }); }
  }

  /* ------------------------------- 主区 ---------------------------------- */
  var MAIN_TEMPLATE =
    '<div class="ws-main-inner">' +
    '  <div class="ws-main-head">' +
    '    <div class="ws-crumbs" data-ref="crumbs"><span class="ws-crumb-home">我的视频</span></div>' +
    '    <div class="ws-main-actions">' +
    '      <button class="ws-btn" type="button" data-act="import-files" title="导入单个/多个文件">' + icon('upload', 14) + '<span data-ref="importFilesLabel">导入文件</span></button>' +
    '      <button class="ws-btn" type="button" data-act="import-folder" title="导入整个文件夹（保留多级目录）">' + icon('folderUp', 14) + '<span data-ref="importFolderLabel">导入文件夹</span></button>' +
    '      <button class="ws-btn primary" type="button" data-act="analyze-all" title="批量分析所有可分析视频">' + icon('analyze', 14) + '<span data-ref="analyzeAllLabel">分析全部</span></button>' +
    '      <button class="ws-icon-btn" type="button" data-act="refresh-tree" title="刷新" aria-label="刷新">' + icon('refresh') + '</button>' +
    '    </div>' +
    '  </div>' +
    '  <div class="ws-main-body" data-ref="mainBody"></div>' +
    '  <div class="ws-jobbar" data-ref="jobbar" hidden></div>' +
    '  <div class="ws-progress" data-ref="progress" hidden aria-live="polite"></div>' +
    '  <div class="ws-drop-overlay" data-ref="dropOverlay" hidden aria-hidden="true">' +
    '    <div class="ws-drop-card">' + icon('folderUp', 34) +
    '      <b>松开以导入到我的视频</b><em>支持文件与整个文件夹（保留多级目录）</em></div>' +
    '  </div>' +
    '  <input class="ws-hidden-input" data-ref="fileInput" type="file" multiple ' +
    'accept="video/*,.mp4,.mov,.m4v,.webm,.avi,.txt,.srt,.json,.jpg,.jpeg,.png,.webp,.zip" tabindex="-1" aria-hidden="true">' +
    '  <input class="ws-hidden-input" data-ref="zipInput" type="file" multiple ' +
    'accept=".zip,application/zip,application/x-zip-compressed" tabindex="-1" aria-hidden="true">' +
    '  <input class="ws-hidden-input" data-ref="dirInput" type="file" webkitdirectory directory multiple tabindex="-1" aria-hidden="true">' +
    '</div>';

  function mountMain(container, options) {
    if (!container) return null;
    container.innerHTML = MAIN_TEMPLATE;
    var root = q(container, '.ws-main-inner') || container;
    var record = registerMount('main', root, updateMain);
    record.options = options || {};
    bindMain(root);
    updateMain();
    return root;
  }
  function updateMain() {
    var record = findMount('main');
    if (!record) return;
    var root = record.root;
    var body = q(root, '[data-ref="mainBody"]');
    var crumbs = q(root, '[data-ref="crumbs"]');
    var copy = copyText();
    var project = currentProject();
    var hasProject = !!state.projectId;
    applyPageCopy();
    var importFilesLabel = q(root, '[data-ref="importFilesLabel"]');
    if (importFilesLabel) importFilesLabel.textContent = isProviderMode() ? '导入文件' : '导入视频';
    var importFolderLabel = q(root, '[data-ref="importFolderLabel"]');
    if (importFolderLabel) importFolderLabel.textContent = '导入文件夹';
    var analyzeAllLabel = q(root, '[data-ref="analyzeAllLabel"]');
    if (analyzeAllLabel) analyzeAllLabel.textContent = copy.analyzeAll;
    qa(root, '[data-act="import-files"], [data-act="import-folder"], [data-act="analyze-all"]')
      .forEach(function (button) {
        button.disabled = !hasProject;
        // 客户版上传区在「我的视频」列表顶部，主头部只留刷新；provider 保留高级操作
        var hide = !isProviderMode() && !state.selectedPath && !state.result;
        button.hidden = hide;
        button.style.display = hide ? 'none' : '';
      });
    // 客户版：页面顶部已有「刷新」按钮，主头部重复的刷新图标隐藏
    qa(root, '.ws-main-actions [data-act="refresh-tree"]').forEach(function (button) {
      var hideRefresh = !isProviderMode();
      button.hidden = hideRefresh;
      button.style.display = hideRefresh ? 'none' : '';
    });
    if (crumbs) {
      var crumbFile = '';
      if (state.selectedPath) {
        var selectedNode = state.tree ? findNode(state.tree.root, state.selectedPath) : null;
        crumbFile = selectedNode ? nodeDisplayName(selectedNode) : state.selectedPath;
      }
      if (!isProviderMode() && !state.selectedPath && !state.result) {
        crumbs.innerHTML = '';
        crumbs.hidden = true;
      } else {
        crumbs.hidden = false;
        crumbs.innerHTML = '<span class="ws-crumb-home">' + esc(copy.pageTitle) + '</span>' +
          (project ? '<span class="ws-crumb-sep">/</span><span class="ws-crumb-current">' +
            esc(project.name || project.id) + '</span>' : '') +
          (state.selectedPath ? '<span class="ws-crumb-sep">/</span><span class="ws-crumb-file">' +
            esc(isProviderMode() ? state.selectedPath : crumbFile) + '</span>' : '');
      }
    }
    if (!body) return;
    if (state.projectsLoading && !state.projects.length) {
      body.innerHTML = skeletonMainHtml('正在加载我的视频…');
    } else if (state.projectsError) {
      body.innerHTML = apiErrorHtml(state.projectsError);
    } else if (!hasProject) {
      body.innerHTML = noProjectHtml();
    } else if (state.treeError && !state.tree) {
      body.innerHTML = treeErrorHtml(state.treeError);
    } else if (state.treeLoading && !state.tree) {
      body.innerHTML = skeletonMainHtml('正在加载我的视频…');
    } else if (state.resultLoading) {
      body.innerHTML = skeletonResultHtml();
    } else if (state.result) {
      body.innerHTML = state.resultHandled ? externalResultHtml() : internalResultHtml(state.result);
    } else if (state.selectedPath) {
      body.innerHTML = fileDetailHtml(state.selectedPath);
    } else {
      // Round6：客户版「我的视频」= 精简上传区 + 3 统计 + 视频列表；provider 保留项目工作区视图
      body.innerHTML = isProviderMode() ? projectOverviewHtml() : videoLibraryHtml();
    }
    renderJobBar(root);
    renderUploadPanel(root);
    fillTextPreview(root);
    bindVideoTimeline(root);
    if (!isProviderMode() && !state.selectedPath && !state.result && !state.resultLoading) {
      setTimeout(hydrateVideoMedia, 80);
    }
  }

  function bindMain(root) {
    root.addEventListener('click', function (event) {
      // Round8：点击视频行/标题 → 独立拆解页（按钮/链接/输入等交互元素不触发）
      var rowEl = event.target.closest && event.target.closest('.ws-vrow');
      if (rowEl && !event.target.closest('button, a, input, select, textarea, [data-act]')) {
        event.preventDefault();
        openVideoPage(rowEl.getAttribute('data-video-id') || '');
        return;
      }
      var actionEl = event.target.closest && event.target.closest('[data-act]');
      if (!actionEl) return;
      var act = actionEl.getAttribute('data-act');
      var path = actionEl.getAttribute('data-path') || state.selectedPath;
      switch (act) {
        case 'import-files': event.preventDefault(); openFilePicker(false); break;
        case 'import-folder': event.preventDefault(); openFilePicker(true); break;
        case 'lib-upload-video': event.preventDefault(); openFilePicker(false); break;
        case 'lib-upload-zip': event.preventDefault(); openZipPicker(); break;
        case 'lib-upload-folder': event.preventDefault(); openFilePicker(true); break;
        case 'lib-pick': event.preventDefault(); openFilePicker(false); break;
        case 'open-video-page':
          event.preventDefault();
          openVideoPage(actionEl.getAttribute('data-video-id') || '');
          break;
        case 'diagnose':
          event.preventDefault();
          openVideoDiagnosis(actionEl.getAttribute('data-video-id') || '');
          break;
        case 'play-video':
          event.preventDefault();
          openVideoPlayer({
            path: actionEl.getAttribute('data-path') || path,
            videoId: actionEl.getAttribute('data-video-id') || state.selectedVideoId || ''
          });
          break;
        case 'video-more': event.preventDefault(); openVideoMoreMenu(actionEl); break;
        case 'toggle-index':
          event.preventDefault();
          toggleVideoIndex(actionEl.getAttribute('data-video-id') || '');
          break;
        case 'load-index':
          event.preventDefault();
          loadVideoIndex(actionEl.getAttribute('data-video-id') || '', { force: true });
          break;
        case 'trigger-index':
        case 'retry-index':
          event.preventDefault();
          triggerVideoIndex(actionEl.getAttribute('data-video-id') || '', true);
          break;
        case 'open-scripts': event.preventDefault(); openVideosScripts(); break;
        case 'videos-retry':
          event.preventDefault();
          loadVideos(state.projectId);
          break;
        case 'analyze-all': event.preventDefault(); startAnalyze(null); break;
        case 'refresh-tree': event.preventDefault(); refreshTree(); break;
        case 'new-project': event.preventDefault(); openNewProject(); break;
        case 'retry-projects': event.preventDefault(); loadProjects(); break;
        case 'create-first-project': event.preventDefault(); openNewProject(); break;
        case 'open-result': event.preventDefault(); if (path) openResult(path); break;
        case 'analyze-file': event.preventDefault(); if (path) startAnalyze([path]); break;
        case 'upload-shot':
          event.preventDefault();
          if (path) {
            uploadShotForScript({
              path: path,
              scriptId: actionEl.getAttribute('data-script-id') || '',
              title: actionEl.getAttribute('data-title') || ''
            });
          }
          break;
        case 'goto-script':
          event.preventDefault();
          location.hash = '#/survey';
          break;
        case 'open-script-raw':
          event.preventDefault();
          if (path) openScriptRaw(path);
          break;
        case 'rename-file': event.preventDefault(); if (path) openRenameNode(path); break;
        case 'delete-file': event.preventDefault(); if (path) confirmDeleteNodes([path]); break;
        case 'delete-project': event.preventDefault(); confirmDeleteProject(); break;
        case 'rename-project': event.preventDefault(); openRenameProject(); break;
        case 'select-project': event.preventDefault(); selectProject(actionEl.getAttribute('data-project')); break;
        case 'close-result': event.preventDefault(); closeResult(); break;
        case 'reopen-result': event.preventDefault(); if (state.resultPath) openResult(state.resultPath); break;
        case 'show-inline-result':
          event.preventDefault();
          state.resultHandled = false;
          renderAll('result');
          break;
        case 'job-cancel': event.preventDefault(); cancelJob(); break;
        case 'job-retry': event.preventDefault(); retryJob(); break;
        case 'job-hide': event.preventDefault(); state.jobVisible = false; renderAll('job'); break;
        case 'job-show': event.preventDefault(); state.jobVisible = true; renderAll('job'); break;
        case 'job-refresh': event.preventDefault(); if (state.jobId) attachJob(state.jobId); break;
        case 'upload-cancel': event.preventDefault(); cancelUploads(); break;
        case 'upload-close': event.preventDefault(); hideUploadPanel(); break;
        case 'upload-retry': event.preventDefault(); retryFailedUploads(false); break;
        case 'upload-overwrite': event.preventDefault(); retryFailedUploads(true); break;
        case 'report-open': break; // <a target=_blank> 原生行为
        default: break;
      }
    });
    root.addEventListener('change', function (event) {
      if (event.target.matches && event.target.matches('[data-ref="fileInput"]')) {
        var entries = entriesFromFileList(event.target.files);
        event.target.value = '';
        if (entries.length) startUpload(entries);
      } else if (event.target.matches && event.target.matches('[data-ref="zipInput"]')) {
        var zipEntries = entriesFromFileList(event.target.files);
        event.target.value = '';
        if (zipEntries.length) startUpload(zipEntries);
      } else if (event.target.matches && event.target.matches('[data-ref="dirInput"]')) {
        var dirEntries = entriesFromFileList(event.target.files);
        event.target.value = '';
        if (dirEntries.length) startUpload(dirEntries);
      }
    });
    // 结果页视频时间轴/关键帧联动
    root.addEventListener('click', function (event) {
      var seekEl = event.target.closest && event.target.closest('[data-seek]');
      if (!seekEl) return;
      var video = q(root, 'video.ws-video');
      if (!video) return;
      var seconds = Number(seekEl.getAttribute('data-seek'));
      if (!isFinite(seconds)) return;
      try {
        video.currentTime = Math.max(0, seconds);
        video.play().catch(function () { /* 自动播放被阻止：忽略 */ });
      } catch (e) { /* noop */ }
      event.preventDefault();
    });
    // 拖拽
    bindDropZone(root, function () { return state.projectId; });
  }

  function openFilePicker(isFolder, kind) {
    var record = findMount('main');
    if (!record) return;
    if (!state.projectId) { openNewProject(); return; }
    var selector = kind === 'zip' ? '[data-ref="zipInput"]'
      : (isFolder ? '[data-ref="dirInput"]' : '[data-ref="fileInput"]');
    var input = q(record.root, selector);
    if (input) { try { input.value = ''; input.click(); } catch (e) { /* noop */ } }
  }
  function openZipPicker() { openFilePicker(false, 'zip'); }
  function entriesFromFileList(fileList) {
    var files = Array.prototype.slice.call(fileList || []);
    return files.map(function (file) {
      var relative = file.webkitRelativePath || file.name || '';
      return { file: file, rel: relative };
    }).filter(function (entry) { return !!entry.file; });
  }

  /* ======================================================================== */
  /* 目录树渲染                                                                */
  /* ======================================================================== */
  function isExpanded(path) { return !!state.expanded[path]; }
  function toggleDir(node) {
    state.expanded[node.path] = !state.expanded[node.path];
    saveExpanded(state.projectId);
    updateSidebar();
  }
  function filterMatch(node, keyword) {
    if (!keyword) return true;
    if (String(node.name || '').toLowerCase().indexOf(keyword) >= 0) return true;
    if (node.type === 'dir') {
      return (node.children || []).some(function (child) { return filterMatch(child, keyword); });
    }
    return false;
  }
  function treeHtml() {
    if (state.projectsLoading && !state.projects.length) return skeletonTreeHtml();
    if (state.projectsError) {
      return '<div class="ws-tree-error">' + icon('alert', 16) +
        '<b>本机 API 未连接</b><span>' + esc(state.projectsError.message || '') + '</span>' +
        '<button class="ws-btn ws-btn-sm" type="button" data-act="refresh-tree">重试</button></div>';
    }
    if (!state.projectId) {
      return '<div class="ws-tree-empty">' + icon('folder', 26) +
        '<b>' + (isProviderMode() ? '还没有项目' : '还没有我的视频') + '</b><span>' +
        (isProviderMode() ? '点击右上角「新建项目」，或从左侧拖入文件夹自动创建'
          : '把拍好的视频拖进来，或先去「生成脚本」') + '</span></div>';
    }
    if (state.treeLoading && !state.tree) return skeletonTreeHtml();
    if (state.treeError) {
      return '<div class="ws-tree-error">' + icon('alert', 16) +
        '<b>文件树加载失败</b><span>' + esc(state.treeError.message || '') + '</span>' +
        '<button class="ws-btn ws-btn-sm" type="button" data-act="refresh-tree">重试</button></div>';
    }
    if (!state.tree || !state.tree.root) return '';
    var keyword = state.filter.trim().toLowerCase();
    var children = state.tree.root.children || [];
    if (!children.length) {
      return '<div class="ws-tree-empty">' + icon('upload', 26) +
        '<b>' + (isProviderMode() ? '项目还是空的' : '还没有视频') + '</b><span>' +
        (isProviderMode() ? '拖入视频文件或整个文件夹开始' : '拖入拍好的视频，或先到「生成脚本」') + '</span>' +
        '<button class="ws-btn ws-btn-sm" type="button" data-act="import-files">' +
        (isProviderMode() ? '导入文件' : '上传视频') + '</button></div>';
    }
    if (keyword && !children.some(function (child) { return filterMatch(child, keyword); })) {
      return '<div class="ws-tree-empty compact">没有匹配「' + esc(state.filter) + '」的文件</div>';
    }
    return treeNodesHtml(children, 0, keyword);
  }
  function treeNodesHtml(children, depth, keyword) {
    var html = '';
    (children || []).forEach(function (node) {
      if (!filterMatch(node, keyword)) return;
      if (node.type === 'dir') {
        var open = keyword ? true : isExpanded(node.path);
        html += dirRowHtml(node, depth, open);
        if (open) {
          html += '<div class="ws-group" role="group" data-dir-path="' + attr(node.path) + '">' +
            treeNodesHtml(node.children || [], depth + 1, keyword) + '</div>';
        }
      } else {
        html += fileRowHtml(node, depth);
      }
    });
    return html;
  }
  function dirRowHtml(node, depth, open) {
    var stats = node.stats || {};
    return '<div class="ws-row ws-dir' + (open ? ' open' : '') + '" role="treeitem"' +
      ' tabindex="-1" aria-level="' + (depth + 1) + '" aria-expanded="' + (open ? 'true' : 'false') + '"' +
      ' data-path="' + attr(node.path) + '" data-type="dir" data-dir-path="' + attr(node.path) + '"' +
      ' title="' + attr(node.path + ' · ' + (stats.files || 0) + ' 文件') + '">' +
      '<span class="ws-row-pad" style="width:' + (depth * 14) + 'px" aria-hidden="true"></span>' +
      '<span class="ws-chev">' + icon('chevron', 13) + '</span>' +
      '<span class="ws-row-ico dir">' + icon(open ? 'folderOpen' : 'folder', 15) + '</span>' +
      '<span class="ws-name">' + esc(node.name) + '</span>' +
      '<span class="ws-row-count">' + num(stats.files || 0, 0) + '</span>' +
      '<button class="ws-row-more" type="button" data-act="row-menu" tabindex="-1" aria-label="目录操作">' +
      icon('more', 14) + '</button></div>';
  }
  function statusBadgeHtml(node) {
    var analysis = node.analysis || {};
    var status = analysis.status || 'none';
    if (node.role === 'script_video') {
      var shoot = node.shoot || {};
      if (shoot.status === 'shot') {
        return '<span class="ws-badge shot" title="已上传成片，可查看诊断">已拍摄</span>';
      }
      return '<span class="ws-badge toshoot" title="打开可直接上传成片，自动分析">待拍摄</span>';
    }
    if (node.type === 'file' && node.role === 'transcript') {
      return '<span class="ws-badge role" title="同名文案将作为该视频的分析素材">文案</span>';
    }
    if (status === 'done') {
      var tierValue = tierText(analysis.tier);
      var tier = tierValue ? esc(tierValue) + ' · ' : '';
      return '<span class="ws-badge done" title="' +
        attr((analysis.tier_label || '') + ' · 建议 ' + (analysis.advice_count || 0) + ' 条') + '">' +
        tier + '已完成</span>';
    }
    if (status === 'failed') {
      return '<span class="ws-badge failed" title="' +
        attr((analysis.error && analysis.error.message) || '分析失败，可重试') + '">失败</span>';
    }
    if (status === 'decomposing') return '<span class="ws-badge running">拆解中</span>';
    if (status === 'scoring') return '<span class="ws-badge running">评分中</span>';
    if (status === 'pending') return '<span class="ws-badge pending">待分析</span>';
    if (node.role === 'transcript') return '<span class="ws-badge role">文案</span>';
    if (node.kind === 'video' || isText(node.name)) return '<span class="ws-badge pending">待分析</span>';
    return '';
  }
  function fileRowHtml(node, depth) {
    var analysis = node.analysis || {};
    var selected = node.path === state.selectedPath;
    var progress = '';
    if ((analysis.status === 'decomposing' || analysis.status === 'scoring') && analysis.progress) {
      progress = '<span class="ws-mini-prog" aria-hidden="true"><i style="width:' +
        Math.round(Math.min(1, analysis.progress) * 100) + '%"></i></span>';
    }
    return '<div class="ws-row ws-file' + (selected ? ' active' : '') + '" role="treeitem"' +
      ' tabindex="-1" aria-level="' + (depth + 1) + '" aria-selected="' + (selected ? 'true' : 'false') + '"' +
      ' data-path="' + attr(node.path) + '" data-type="file" data-kind="' + attr(node.kind || '') + '"' +
      ' title="' + attr(node.path + ' · ' + fmtBytes(node.size)) + '">' +
      '<span class="ws-row-pad" style="width:' + (depth * 14) + 'px" aria-hidden="true"></span>' +
      '<span class="ws-row-ico kind-' + attr(node.role === 'script_video' ? 'script' : (node.kind || 'file')) + '">' +
      icon(node.role === 'script_video' ? 'script' : kindIcon(node.kind), 15) + '</span>' +
      '<span class="ws-name">' + esc(nodeDisplayName(node)) + '</span>' +
      '<span class="ws-size">' + fmtBytes(node.size) + '</span>' +
      statusBadgeHtml(node) + progress +
      '<button class="ws-row-more" type="button" data-act="row-menu" tabindex="-1" aria-label="文件操作">' +
      icon('more', 14) + '</button></div>';
  }
  function skeletonTreeHtml() {
    var html = '';
    for (var i = 0; i < 6; i++) {
      html += '<div class="ws-row ws-skeleton"><span class="skeleton" style="width:' +
        (48 + ((i * 13) % 42)) + '%"></span></div>';
    }
    return html;
  }

  /* ======================================================================== */
  /* 主区内容渲染                                                              */
  /* ======================================================================== */
  function skeletonMainHtml(label) {
    return '<div class="ws-skeleton-main">' +
      '<div class="ws-skeleton-head"><span class="skeleton" style="width:220px;height:20px"></span>' +
      '<span class="skeleton" style="width:120px;height:14px"></span></div>' +
      '<div class="ws-kpi-row">' +
      [1, 2, 3, 4].map(function () {
        return '<div class="ws-kpi"><span class="skeleton" style="width:60%;height:12px"></span>' +
          '<span class="skeleton" style="width:40%;height:26px;margin-top:10px"></span></div>';
      }).join('') +
      '</div><div class="ws-skeleton-block"><span class="skeleton" style="height:120px"></span></div>' +
      '<div class="ws-loading-label">' + esc(label || '加载中…') + '</div></div>';
  }
  function skeletonResultHtml() {
    return '<div class="ws-result">' +
      '<div class="ws-result-head"><div class="ws-skeleton-head">' +
      '<span class="skeleton" style="width:260px;height:22px"></span></div></div>' +
      '<div class="ws-kpi-row"><div class="ws-kpi"><span class="skeleton" style="height:80px"></span></div>' +
      '<div class="ws-kpi"><span class="skeleton" style="height:80px"></span></div></div>' +
      '<div class="ws-skeleton-block"><span class="skeleton" style="height:160px"></span></div>' +
      '<div class="ws-loading-label">正在加载分析结果…</div></div>';
  }
  function errorDetailsHtml(error) {
    var steps = (error && error.next_steps) || [];
    return (steps.length ? '<ul class="ws-err-steps">' + steps.map(function (step) {
      return '<li>' + esc(step) + '</li>';
    }).join('') + '</ul>' : '');
  }
  function apiErrorHtml(error) {
    if (isProviderMode()) {
      return '<div class="errbox ws-errbox"><span class="err-ico">' + icon('alert', 20) + '</span>' +
        '<div style="flex:1"><h3>项目工作区需要本机后端服务</h3>' +
        '<p>' + esc((error && error.message) || '无法连接 /api/projects') + '</p>' +
        errorDetailsHtml(error) +
        '<div class="err-actions"><button class="btn btn-primary" type="button" data-act="retry-projects">重试连接</button>' +
        '<span class="ws-muted">在 product 目录运行 <code>python app/server.py</code> 或 <code>start.bat</code></span></div>' +
        '</div></div>';
    }
    return '<div class="errbox ws-errbox"><span class="err-ico">' + icon('alert', 20) + '</span>' +
      '<div style="flex:1"><h3>视频服务暂时没准备好</h3>' +
      '<p>请确认产品服务已启动，然后点下面按钮重试。</p>' +
      '<div class="err-actions"><button class="btn btn-primary" type="button" data-act="retry-projects">重新连接</button>' +
      '</div></div></div>';
  }
  function treeErrorHtml(error) {
    return '<div class="errbox ws-errbox"><span class="err-ico">' + icon('alert', 20) + '</span>' +
      '<div style="flex:1"><h3>视频加载失败</h3><p>' +
      esc(isProviderMode() ? ((error && error.message) || '未知错误') : '请稍后重试') + '</p>' +
      (isProviderMode() ? errorDetailsHtml(error) : '') +
      '<div class="err-actions"><button class="btn btn-primary" type="button" data-act="refresh-tree">重试</button></div>' +
      '</div></div>';
  }
  function noProjectHtml() {
    if (!isProviderMode()) {
      return '<div class="empty ws-empty-state">' +
        '<div class="em-ico">' + icon('folderUp', 30) + '</div>' +
        '<h3>开始整理你的视频</h3>' +
        '<p>先从「生成脚本」拿到照着拍的脚本；拍完把视频拖进来，我们会自动拆解、评分，告诉你哪里能改。</p>' +
        '<div class="em-actions">' +
        '<a class="btn btn-primary" href="#/survey">' + icon('script', 14) + '生成脚本</a>' +
        '<button class="btn" type="button" data-act="create-first-project">' + icon('plus', 14) + '先建一个视频库</button>' +
        '</div></div>';
    }
    return '<div class="empty ws-empty-state">' +
      '<div class="em-ico">' + icon('folderUp', 30) + '</div>' +
      '<h3>创建第一个项目</h3>' +
      '<p>一个项目 = 一个商家 / 一场直播 / 一批导流视频。项目数据保存在本机，支持多级文件夹，拖入即可导入。</p>' +
      '<div class="em-actions"><button class="btn btn-primary" type="button" data-act="create-first-project">' +
      icon('plus', 14) + '新建项目</button>' +
      '<button class="btn" type="button" data-act="retry-projects">' + icon('refresh', 14) + '重新检测后端</button></div>' +
      '</div>';
  }
  function projectOverviewHtml() {
    var stats = (state.tree && state.tree.stats) || (currentProject() && currentProject().stats) || {};
    var children = (state.tree && state.tree.root && state.tree.root.children) || [];
    var copy = copyText();
    var files = [];
    (function walk(nodes) {
      nodes.forEach(function (node) {
        if (node.type === 'dir') walk(node.children || []);
        else files.push(node);
      });
    })(children);
    var analyzed = files.filter(function (node) {
      return (node.analysis || {}).status === 'done';
    });
    var videos = files.filter(function (node) { return node.kind === 'video'; });
    var running = state.job && (state.job.status === 'pending' || state.job.status === 'running');
    var html = '<div class="ws-kpi-row">' +
      kpiCard(isProviderMode() ? '文件' : '我的素材', num(stats.files || 0, 0),
        isProviderMode() ? '项目内全部文件' : '视频 + 文案') +
      kpiCard(isProviderMode() ? '视频' : '我的视频', num(stats.videos || 0, 0),
        isProviderMode() ? '可拆解分析' : '可自动分析') +
      kpiCard('已分析', num(stats.analyzed || 0, 0), '含评分与建议', 'ok') +
      kpiCard('待拍脚本', num(stats.script_pending || 0, 0),
        (stats.script_shot || 0) ? '已拍 ' + (stats.script_shot || 0) + ' 条' : '按脚本拍完上传') +
      '</div>';
    html += scriptVideosCardHtml();
    if (!children.length && !(state.scriptVideos || []).length) {
      html += '<div class="empty ws-empty-state ws-empty-drop">' +
        '<div class="em-ico">' + icon('folderUp', 32) + '</div>' +
        '<h3>' + esc(copy.emptyTitle) + '</h3>' +
        '<p>' + esc(copy.emptyDesc) + '</p>' +
        '<div class="em-actions">' +
        '<button class="btn btn-primary" type="button" data-act="import-folder">' + icon('folderUp', 14) + '导入文件夹</button>' +
        '<button class="btn" type="button" data-act="import-files">' + icon('upload', 14) + '选择视频</button>' +
        (isProviderMode() ? '' : '<a class="btn" href="#/survey">' + icon('script', 14) + '先去生成脚本</a>') +
        '</div><div class="ws-empty-tip">' + esc(copy.emptyTip) + '</div></div>';
      return html;
    }
    html += '<div class="ws-cols">' +
      '<div class="ws-col">' +
      '<div class="ws-card"><div class="ws-card-head"><b>' + esc(copy.recentTitle) + '</b><span class="ws-muted">' +
      num(files.length, 0) + ' 个文件</span></div><div class="ws-recent">';
    files.slice(0, 8).forEach(function (node) {
      var info = node.analysis || {};
      var action = info.status === 'failed' ? 'analyze-file' : (info.status === 'done' ? 'open-result' : 'analyze-file');
      html += '<button class="ws-recent-row" type="button" data-act="' + action + '" data-path="' +
        attr(node.path) + '">' +
        '<span class="ws-row-ico kind-' + attr(node.kind) + '">' + icon(kindIcon(node.kind), 14) + '</span>' +
        '<span class="ws-recent-name">' + esc(nodeDisplayName(node)) + '</span>' +
        '<span class="ws-recent-meta">' + fmtBytes(node.size) + '</span>' +
        statusBadgeHtml(node) + '</button>';
    });
    html += '</div></div>' +
      '<div class="ws-card"><div class="ws-card-head"><b>' +
      (isProviderMode() ? '使用流程' : '怎么用') + '</b></div>' +
      '<ol class="ws-steps">' +
      (isProviderMode()
        ? '<li><b>拖入文件夹</b><span>保留多级目录；或点「导入文件」逐个添加</span></li>' +
          '<li><b>点「分析全部」</b><span>后台队列逐条拆解 → 特征 → 评分 → 建议，进度实时可见</span></li>' +
          '<li><b>查看结果</b><span>点击视频查看评分/建议；结果工作区展示 L1-L6</span></li>'
        : '<li><b>生成脚本</b><span>填写本次推广信息，拿到可以照着拍的脚本（含分秒/台词/画面）</span></li>' +
          '<li><b>照着拍</b><span>按脚本拍完，把视频拖进「我的视频」</span></li>' +
          '<li><b>看诊断</b><span>自动拆解 + 评分 + 优化建议；还能对照拍摄前的计划</span></li>') +
      '</ol></div></div>' +
      '<div class="ws-col">' +
      '<div class="ws-card"><div class="ws-card-head"><b>分析状态</b>' +
      (running ? '<span class="ws-badge running">进行中</span>' : '') + '</div>' +
      '<div class="ws-status-list">' +
      statusRow('已分析', stats.analyzed || 0, 'ok') +
      statusRow('待分析', stats.pending || 0, 'pending') +
      statusRow('待重试', stats.failed || 0, 'bad') +
      '</div>' +
      '<div class="ws-card-actions">' +
      (analyzed.length ? '<button class="ws-btn" type="button" data-act="open-result" data-path="' +
        attr(analyzed[0].path) + '">查看最近结果</button>' : '') +
      '<button class="ws-btn primary" type="button" data-act="analyze-all">' + icon('analyze', 13) +
      (stats.pending ? (isProviderMode() ? '分析 ' + stats.pending + ' 个待分析文件' : '分析 ' + stats.pending + ' 条视频')
        : (isProviderMode() ? '重新分析全部' : '重新分析')) + '</button>' +
      '</div></div>' +
      '<div class="ws-card ws-tip-card"><div class="ws-card-head"><b>视频信息</b></div>' +
      '<div class="ws-kv"><span>' + (isProviderMode() ? '项目名' : '我的视频') + '</span><b>' +
      esc((currentProject() || {}).name || '—') + '</b></div>' +
      (isProviderMode() ? '<div class="ws-kv"><span>品类</span><b>' +
        esc((currentProject() || {}).category_id || 'beauty_base') + '</b></div>' : '') +
      '<div class="ws-kv"><span>创建时间</span><b>' + esc((currentProject() || {}).created_at || '—') + '</b></div>' +
      (isProviderMode()
        ? '<div class="ws-kv" data-provider-only="1"><span>数据目录</span><b class="mono">userdata/projects/' +
          esc(state.projectId || '') + '</b></div>' : '') +
      (isProviderMode()
        ? '<div class="ws-card-actions" data-provider-only="1">' +
          '<button class="ws-btn" type="button" data-act="rename-project">重命名项目</button>' +
          '<button class="ws-btn danger" type="button" data-act="delete-project">删除项目</button></div>'
        : '') +
      '</div></div></div>';
    return html;
  }

  /** 树/最近文件里客户可见的显示名（脚本条目用标题而非文件名）。 */
  function nodeDisplayName(node) {
    if (node.role === 'script_video') {
      return (node.shoot && node.shoot.title) || String(node.name || '').replace(/\.json$/i, '');
    }
    return node.name;
  }

  /** 「待拍摄 / 已拍摄」脚本文视频卡片（Round4 脚本→我的视频衔接）。 */
  function scriptVideosCardHtml() {
    var rows = state.scriptVideos || [];
    if (!rows.length) return '';
    var pending = rows.filter(function (row) { return row.shoot_status !== 'shot'; });
    var html = '<div class="ws-card ws-script-card"><div class="ws-card-head"><b>' +
      (isProviderMode() ? '按脚本拍摄' : '待拍脚本') + '</b><span class="ws-muted">' +
      rows.length + ' 条脚本 · ' + (rows.length - pending.length) + ' 条已拍</span></div>' +
      '<div class="ws-script-list">';
    rows.slice(0, 6).forEach(function (row) {
      var shot = row.shoot_status === 'shot';
      var predicted = row.predicted || {};
      html += '<div class="ws-script-row" data-script-id="' + attr(row.script_id || '') + '">' +
        '<span class="ws-script-ico">' + icon('script', 16) + '</span>' +
        '<div class="ws-script-info"><b>' + esc(row.title || row.name) + '</b>' +
        '<span>' + (shot ? '已拍摄' : '待拍摄') +
        (predicted.score != null ? ' · 拍摄前预测 ' + num(predicted.score) : '') +
        (row.duration_s ? ' · ' + num(row.duration_s, 0) + ' 秒' : '') + '</span></div>' +
        (shot
          ? '<button class="ws-btn" type="button" data-act="open-result" data-path="' +
            attr(row.video_path || row.path) + '">看诊断</button>'
          : '<button class="ws-btn primary" type="button" data-act="upload-shot" data-path="' +
            attr(row.path) + '" data-script-id="' + attr(row.script_id || '') + '" data-title="' +
            attr(row.title || '') + '">' + icon('upload', 13) + '上传成片</button>') +
        '</div>';
    });
    html += '</div></div>';
    return html;
  }
  function kpiCard(label, value, hint, tone) {
    return '<div class="ws-kpi' + (tone ? ' tone-' + tone : '') + '">' +
      '<span class="ws-kpi-label">' + esc(label) + '</span>' +
      '<b class="ws-kpi-value">' + esc(value) + '</b>' +
      '<span class="ws-kpi-hint">' + esc(hint || '') + '</span></div>';
  }
  function statusRow(label, value, tone) {
    return '<div class="ws-status-row"><span>' + esc(label) + '</span>' +
      '<b class="' + (tone === 'bad' ? 'bad' : tone === 'ok' ? 'ok' : tone === 'pending' ? 'warn' : '') + '">' +
      num(value, 0) + '</b></div>';
  }

  function fileDetailHtml(path) {
    var node = state.tree ? findNode(state.tree.root, path) : null;
    if (!node) return '<div class="ws-muted">文件不存在或已被删除。<button class="ws-btn" type="button" data-act="refresh-tree">刷新</button></div>';
    if (node.role === 'script_video') return scriptDetailHtml(node);
    var info = node.analysis || {};
    var ext = extOf(node.name);
    var customer = !isProviderMode();
    var html = '<div class="ws-file-view">' +
      '<div class="ws-file-head">' +
      '<div class="ws-file-title"><span class="ws-row-ico kind-' + attr(node.kind) + '">' +
      icon(kindIcon(node.kind), 20) + '</span><div><b>' + esc(nodeDisplayName(node)) + '</b>' +
      (customer ? '' : '<div class="ws-file-path mono">' + esc(node.path) + '</div>') + '</div></div>' +
      '<div class="ws-file-badges">' + statusBadgeHtml(node) +
      (node.role === 'transcript' ? '<span class="ws-badge role">作为视频文案素材</span>' : '') +
      (node.script_id ? '<span class="ws-badge script-link">按脚本拍摄</span>' : '') +
      '</div>' +
      '<div class="ws-main-actions">' +
      (isVideo(node.name) || (isText(node.name) && node.role !== 'transcript')
        ? '<button class="ws-btn primary" type="button" data-act="analyze-file" data-path="' + attr(node.path) + '">' +
        icon('analyze', 13) + (info.status === 'done' ? '重新分析' : '分析这条视频') + '</button>' : '') +
      (info.status === 'done' ? '<button class="ws-btn" type="button" data-act="open-result" data-path="' +
        attr(node.path) + '">' + icon('play', 13) + '查看诊断</button>' : '') +
      '<button class="ws-btn" type="button" data-act="rename-file" data-path="' + attr(node.path) + '">重命名</button>' +
      '<button class="ws-btn danger" type="button" data-act="delete-file" data-path="' + attr(node.path) + '">删除</button>' +
      '<button class="ws-btn" type="button" data-act="close-result">关闭</button>' +
      '</div></div>';
    if (isVideo(node.name)) {
      html += '<div class="ws-card ws-media-card"><video class="ws-video" controls preload="metadata" ' +
        'src="' + attr(node.url || api.assetUrl(state.projectId, node.path)) + '"></video>' +
        '<div class="ws-media-meta"><span>' + fmtBytes(node.size) + '</span>' +
        '<span>扩展名 ' + esc(ext) + '</span>' +
        '<span>修改于 ' + esc(node.mtime || '—') + '</span></div></div>';
    } else if (isImage(node.name)) {
      html += '<div class="ws-card ws-media-card"><img class="ws-image-preview" loading="lazy" alt="' +
        attr(node.name) + '" src="' + attr(node.url || api.assetUrl(state.projectId, node.path)) + '">' +
        '<div class="ws-media-meta"><span>' + fmtBytes(node.size) + '</span></div></div>';
    } else if (isText(node.name)) {
      html += '<div class="ws-card"><div class="ws-card-head"><b>文案内容</b>' +
        '<span class="ws-muted">' + (node.role === 'transcript' ? '将作为同名视频的分析素材' : '可直接作为纯文案视频分析') +
        '</span></div><pre class="ws-text-preview" data-ref="textPreview">加载中…</pre></div>';
    } else if (ext === '.json') {
      html += '<div class="ws-card"><div class="ws-card-head"><b>JSON 文件</b></div>' +
        '<pre class="ws-text-preview" data-ref="textPreview">加载中…</pre></div>';
    }
    if (info.status === 'done') {
      html += analysisSummaryCardHtml(info);
    } else if (info.status === 'failed' && info.error) {
      html += '<div class="errbox ws-errbox"><span class="err-ico">' + icon('alert', 18) + '</span>' +
        '<div style="flex:1"><h3>分析失败</h3><p>' + esc(info.error.message || '') + '</p>' +
        errorDetailsHtml(info.error) +
        '<div class="err-actions"><button class="btn btn-primary" type="button" data-act="analyze-file" data-path="' +
        attr(node.path) + '">重试分析</button></div></div></div>';
    } else if (info.status === 'decomposing' || info.status === 'scoring') {
      html += '<div class="ws-card ws-inline-loading"><span class="ws-spinner"></span>' +
        '<div><b>' + (info.status === 'decomposing' ? '正在拆解视频…' : '正在评分并生成建议…') + '</b>' +
        '<div class="ws-muted">' + (isProviderMode() ? '批量分析' : '分析') + '在后台进行，进度会自动刷新。当前 ' +
        Math.round((info.progress || 0) * 100) + '%</div></div></div>';
    } else if (info.status === 'pending') {
      html += '<div class="ws-card ws-inline-loading"><div><b>尚未分析</b>' +
        '<div class="ws-muted">点击「分析此视频」：视频会先拆解（镜头/关键帧/四阶段），再评分并生成优化建议。</div></div>' +
        '<button class="btn btn-primary" type="button" data-act="analyze-file" data-path="' +
        attr(node.path) + '">开始分析</button></div>';
    }
    html += '</div>';
    return html;
  }
  /** 「待拍摄脚本」详情：脚本预览 + 拍摄清单 + 上传成片（Round4 脚本→我的视频）。 */
  function scriptDetailHtml(node) {
    var row = null;
    (state.scriptVideos || []).forEach(function (item) {
      if (item.path === node.path) row = item;
    });
    var script = (row && row.script) || {};
    var meta = script.meta || {};
    var timeline = script.timeline || [];
    var shots = script.shots || [];
    var materials = script.materials_checklist || script.materials || [];
    var liveCta = script.live_cta || script.cta || null;
    var predicted = (row && row.predicted) || script.predicted || {};
    var brief = (row && row.brief) || script.brief_snapshot || {};
    var predictedV1 = predicted.predicted_v1 || {};
    var factors = predicted.factors || {};
    var shot = row ? row.shoot_status === 'shot' : (node.shoot && node.shoot.status === 'shot');
    var title = (row && row.title) || (node.shoot && node.shoot.title) || nodeDisplayName(node);
    var html = '<div class="ws-file-view ws-script-view">' +
      '<div class="ws-file-head">' +
      '<div class="ws-file-title"><span class="ws-row-ico kind-script">' + icon('script', 20) +
      '</span><div><b>' + esc(title) + '</b>' +
      '<div class="ws-file-path">' + (shot ? '已上传成片，可查看诊断' : '照着脚本拍完，上传成片后会自动分析') +
      '</div></div></div>' +
      '<div class="ws-file-badges">' + statusBadgeHtml(node) + '</div>' +
      '<div class="ws-main-actions">' +
      (shot
        ? '<button class="ws-btn primary" type="button" data-act="open-result" data-path="' +
          attr((row && row.video_path) || node.path) + '">' + icon('play', 13) + '查看成片诊断</button>'
        : '<button class="ws-btn primary" type="button" data-act="upload-shot" data-path="' + attr(node.path) +
          '" data-script-id="' + attr((row && row.script_id) || '') + '" data-title="' + attr(title) + '">' +
          icon('upload', 13) + '上传成片</button>') +
      (shot ? '<button class="ws-btn" type="button" data-act="upload-shot" data-path="' + attr(node.path) +
        '" data-script-id="' + attr((row && row.script_id) || '') + '" data-title="' + attr(title) + '">' +
        '重新上传成片</button>' : '') +
      (isProviderMode() ? '<button class="ws-btn" type="button" data-act="open-script-raw" data-path="' +
        attr(node.path) + '">查看脚本 JSON</button>' : '') +
      '<button class="ws-btn danger" type="button" data-act="delete-file" data-path="' + attr(node.path) + '">删除</button>' +
      '<button class="ws-btn" type="button" data-act="close-result">关闭</button></div></div>';
    // 拍摄前预测
    if (predictedV1.score != null || Object.keys(factors).length) {
      html += '<div class="ws-card ws-predicted-card"><div class="ws-card-head"><b>拍摄前预测' +
        '</b><span class="ws-muted">基于同一套多因子内容模型（不是成交预测）</span></div>' +
        (predictedV1.score != null
          ? '<div class="ws-predicted-score"><b>' + num(predictedV1.score) + '</b><span>' +
            esc(predictedV1.label || predictedV1.grade || '') + '</span></div>' : '') +
        (Object.keys(factors).length
          ? '<div class="ws-factor-row">' + Object.keys(factors).map(function (key) {
            return '<span class="ws-factor"><em>' + esc(factorLabel(key)) + '</em><b>' +
              num(factors[key]) + '</b></span>';
          }).join('') + '</div>' : '') +
        ((predicted.gaps || []).length
          ? '<div class="ws-predicted-gaps"><b>薄弱项</b>' + predicted.gaps.slice(0, 4).map(function (gap) {
            return '<span>' + esc(typeof gap === 'string' ? gap : (gap.title || gap.name || '')) + '</span>';
          }).join('') + '</div>' : '') +
        '</div>';
    }
    // 脚本时间轴
    if (timeline.length) {
      html += '<div class="ws-card"><div class="ws-card-head"><b>照着拍 · 分秒脚本</b>' +
        '<span class="ws-muted">' + (meta.duration_label || (meta.duration_s ? meta.duration_s + ' 秒' : '')) +
        '</span></div><div class="ws-script-timeline">';
      timeline.forEach(function (seg, index) {
        html += '<div class="ws-script-seg"><div class="ws-script-seg-time">' +
          esc(fmtTime(seg.start)) + ' – ' + esc(fmtTime(seg.end)) + '</div>' +
          '<div class="ws-script-seg-body">' +
          (seg.visual ? '<div class="ws-seg-line"><b>画面</b><span>' + esc(seg.visual) + '</span></div>' : '') +
          (seg.line || seg.script ? '<div class="ws-seg-line"><b>口播</b><span>' +
            esc(seg.line || seg.script) + '</span></div>' : '') +
          (seg.subtitle ? '<div class="ws-seg-line"><b>字幕</b><span>' + esc(seg.subtitle) + '</span></div>' : '') +
          (seg.tip || seg.shooting_tip ? '<div class="ws-seg-line muted"><b>拍摄提示</b><span>' +
            esc(seg.tip || seg.shooting_tip) + '</span></div>' : '') +
          '</div></div>';
      });
      html += '</div></div>';
    }
    // 镜头/素材/CTA
    if (shots.length) {
      html += '<div class="ws-card"><div class="ws-card-head"><b>镜头清单</b><span class="ws-muted">' +
        shots.length + ' 个镜头</span></div><ol class="ws-shots-list">' +
        shots.slice(0, 12).map(function (shotItem) {
          return '<li><b>' + esc(shotItem.name || shotItem.title || ('镜头 ' + (shotItem.index || ''))) + '</b>' +
            '<span>' + esc(shotItem.description || shotItem.desc || '') + '</span>' +
            (shotItem.duration || shotItem.duration_s ? '<em>' + num(shotItem.duration || shotItem.duration_s) + 's</em>' : '') +
            '</li>';
        }).join('') + '</ol></div>';
    }
    if (Array.isArray(materials) && materials.length) {
      html += '<div class="ws-card"><div class="ws-card-head"><b>拍摄前准备</b></div><ul class="ws-materials">' +
        materials.slice(0, 12).map(function (item) {
          return '<li>' + esc(typeof item === 'string' ? item : (item.name || item.title || '')) + '</li>';
        }).join('') + '</ul></div>';
    }
    if (liveCta) {
      var ctaText = typeof liveCta === 'string' ? liveCta
        : (liveCta.text || liveCta.line || liveCta.plain || '');
      if (ctaText) {
        html += '<div class="ws-card ws-cta-card"><div class="ws-card-head"><b>进房引导话术</b></div>' +
          '<p class="ws-cta-text">“' + esc(ctaText) + '”</p></div>';
      }
    }
    html += '<div class="ws-result-foot"><span>保存自脚本工作台 · 上传成片后自动拆解/评分</span>' +
      '<span>结果为多因子量化测量，不构成成交承诺</span></div></div>';
    return html;
  }
  function factorLabel(key) {
    return { hook: '钩子', pain: '痛点', proof: '证明', mechanism: '机制', cta: '引导' }[key] || key;
  }

  function analysisSummaryCardHtml(info) {    var tier = tierText(info.tier);
    return '<div class="ws-card ws-analysis-card">' +
      '<div class="ws-analysis-head">' +
      '<div class="ws-tier-box tier-' + attr(tier.toLowerCase() || 'b') + '">' +
      '<b>' + esc(tier || '—') + '</b><span>' + esc(info.tier_label || '') + '</span></div>' +
      '<div class="ws-analysis-score"><span>主口径评分</span><b>' + num(info.score) + '</b>' +
      (info.engine ? '<em>' + esc(info.engine) + '</em>' : '') + '</div>' +
      '<div class="ws-analysis-facts">' +
      '<span>建议 <b>' + num(info.advice_count || 0, 0) + '</b> 条</span>' +
      '<span>更新于 <b>' + esc(timeLabel(info.updated_at)) + '</b></span>' +
      '</div>' +
      '<button class="ws-btn primary" type="button" data-act="open-result" data-path="' +
      attr(info.path || state.selectedPath) + '">打开结果工作区</button>' +
      '</div></div>';
  }

  /* --------------------------- 结果视图（兜底） --------------------------- */
  function closeResult() {
    state.result = null; state.resultPath = null; state.resultLoading = false;
    state.resultError = null; state.resultHandled = false;
    renderAll('result');
  }
  function externalResultHtml() {
    return '<div class="ws-card ws-external-result">' + icon('check', 22) +
      '<div><b>结果已交给「分析结果」工作区展示</b>' +
      '<div class="ws-muted">宿主页已接管 lf:workspace:result 事件（L1-L6 多层级结果视图）。</div></div>' +
      '<div class="ws-card-actions">' +
      '<button class="ws-btn" type="button" data-act="reopen-result">再次打开</button>' +
      '<button class="ws-btn" type="button" data-act="show-inline-result">在此页查看简版</button>' +
      '<button class="ws-btn" type="button" data-act="close-result">关闭</button></div></div>';
  }
  function internalResultHtml(detail) {
    var item = detail.item || {};
    var analysis = detail.analysis || (item.analysis && item.analysis.detail) || {};
    var primary = analysis.primary || {};
    var tier = tierText(primary.tier);
    var tierLabel = primary.label || primary.tier_plain || '';
    var engine = analysis.engine || primary.engine || '';
    var score = primary.score;
    if (score == null) {
      score = analysis.dei_measured != null ? analysis.dei_measured
        : analysis.dei_content != null ? analysis.dei_content : null;
    }
    var keyReasons = analysis.key_reasons || [];
    var dims = (analysis.v2 && analysis.v2.dimensions) || analysis.dimensions || [];
    if (!dims.length && analysis.v1 && analysis.v1.dimensions) dims = analysis.v1.dimensions;
    var indicators = analysis.indicators || [];
    var advice = analysis.advice || {};
    var adviceItems = advice.items || [];
    var decomposition = analysis.decomposition || analysis.timeline || null;
    var html = '<div class="ws-result">' +
      '<div class="ws-result-head">' +
      '<div class="ws-result-title"><span class="ws-row-ico kind-' + attr(item.kind) + '">' +
      icon(kindIcon(item.kind), 18) + '</span><div><b>' + esc(item.name || detail.path) + '</b>' +
      '<div class="ws-muted mono">' + esc(detail.path || '') + '</div></div></div>' +
      '<div class="ws-main-actions">' +
      (analysis.report_url ? '<a class="ws-btn" href="' + attr(analysis.report_url) +
        '" target="_blank" rel="noopener">完整报告</a>' : '') +
      '<button class="ws-btn" type="button" data-act="analyze-file" data-path="' + attr(detail.path) + '">重新分析</button>' +
      '<button class="ws-btn" type="button" data-act="close-result">关闭</button></div></div>' +
      '<div class="ws-score-band">' +
      '<div class="ws-score-main"><span class="ws-score-label">' +
      esc(primary.metric === 'dei_measured' ? '实测 DEI' : primary.metric === 'dei_content'
        ? '内容评估 DEI' : primary.metric === 'v1_content_score' ? 'v1 内容分' : '主口径评分') + '</span>' +
      '<div class="ws-score-number">' + (score == null ? '—' : num(score)) + '</div>' +
      '<div class="ws-tier-pill tier-' + attr(String(tier).toLowerCase() || 'b') + '">' +
      esc(tier || '—') + (tierLabel ? ' · ' + esc(tierLabel) : '') + '</div></div>' +
      '<div class="ws-score-side">' +
      '<div class="ws-score-fact"><span>引擎</span><b>' + esc(engine || '—') + '</b></div>' +
      '<div class="ws-score-fact"><span>v1 内容分</span><b>' +
      (analysis.v1 && analysis.v1.score != null ? num(analysis.v1.score) : '—') + '</b></div>' +
      '<div class="ws-score-fact"><span>优化建议</span><b>' + num(adviceItems.length, 0) + ' 条</b></div>' +
      '<div class="ws-score-fact"><span>口径</span><b>' +
      esc(analysis.caliber === 'measured' ? '实测（口径 A）' : '内容评估（口径 B）') + '</b></div>' +
      '</div>' +
      '<div class="ws-score-note">' + esc(analysis.caliber_note || 'DEI 为多因子测量，不是成交预测。') + '</div>' +
      '</div>';
    if (keyReasons.length) {
      html += '<div class="ws-card"><div class="ws-card-head"><b>关键原因</b>' +
        '<span class="ws-muted">来自维度失分与高优建议</span></div><div class="ws-reasons">' +
        keyReasons.slice(0, 3).map(function (reason, index) {
          return '<div class="ws-reason"><span class="ws-reason-index">' + (index + 1) + '</span>' +
            '<div><b>' + esc(reason.title || '') + '</b>' +
            (reason.plain ? '<em class="ws-reason-plain">' + esc(reason.plain) + '</em>' : '') +
            '<p>' + esc(reason.detail || '') + '</p></div>' +
            (reason.impact != null ? '<span class="ws-reason-impact">影响 ' + num(reason.impact) + '</span>' : '') +
            '</div>';
        }).join('') + '</div></div>';
    }
    if (dims.length) {
      html += '<div class="ws-card"><div class="ws-card-head"><b>四维表现</b>' +
        '<span class="ws-muted">0-100 分 · 类内条件化权重</span></div><div class="ws-dims">' +
        dims.map(function (dim) {
          var value = normScore(dim.score);
          var width = value == null ? 0 : Math.max(0, Math.min(100, value));
          var weight = dim.weight != null ? (Number(dim.weight) <= 1 ? Number(dim.weight) * 100 : Number(dim.weight)) : null;
          return '<div class="ws-dim"><div class="ws-dim-head"><span>' +
            esc(dim.name || dim.id) + '</span><b>' + (value == null ? '—' : num(value)) + '</b></div>' +
            '<div class="ws-bar"><i style="width:' + width + '%"></i></div>' +
            '<div class="ws-dim-meta">' + (weight != null ? '权重 ' + num(weight) + '%' : '') +
            (dim.source ? ' · ' + esc(dim.source) : '') + '</div></div>';
        }).join('') + '</div></div>';
    }
    if (adviceItems.length) {
      var groups = advice.groups || groupAdvice(adviceItems);
      html += '<div class="ws-card"><div class="ws-card-head"><b>优化建议</b>' +
        '<span class="ws-muted">共 ' + adviceItems.length + ' 条 · 按优先级</span></div>' +
        '<div class="ws-advice-groups">' +
        ['P0', 'P1', 'P2'].map(function (priority) {
          var list = groups[priority] || [];
          if (!list.length) return '';
          return '<div class="ws-advice-group" data-priority="' + priority + '">' +
            '<div class="ws-advice-group-head"><span class="ws-pri pri-' + priority + '">' + priority + '</span>' +
            '<b>' + (priority === 'P0' ? '立改' : priority === 'P1' ? '提升' : '加分') + '</b>' +
            '<span class="ws-muted">' + list.length + ' 条</span></div>' +
            list.map(function (entry) {
              return '<details class="ws-advice-item"><summary>' +
                '<span class="ws-advice-title">' + esc(entry.issue || entry.title || '建议') + '</span>' +
                (entry.stage_plain || entry.stage ? '<span class="ws-advice-stage">' +
                  esc(entry.stage_plain || entry.stage) + '</span>' : '') + '</summary>' +
                '<div class="ws-advice-body">' +
                (entry.dimension_plain ? '<div class="ws-advice-dim">对应维度：' + esc(entry.dimension_plain) + '</div>' : '') +
                (entry.suggestion ? '<div class="ws-advice-row"><b>怎么改</b><p>' + esc(entry.suggestion) + '</p></div>' : '') +
                (entry.before || entry.after
                  ? '<div class="ws-advice-row"><b>改写示例</b><p class="ws-before">' +
                    esc(entry.before || '') + '</p><p class="ws-after">' + esc(entry.after || '') + '</p></div>' : '') +
                (entry.why ? '<div class="ws-advice-row"><b>为什么有效</b><p>' + esc(entry.why) + '</p></div>' : '') +
                (entry.time_windows && entry.time_windows.length
                  ? '<div class="ws-advice-windows">' + entry.time_windows.map(function (win) {
                    return '<button class="ws-chip" type="button" data-seek="' + Number(win.start || 0) + '">' +
                      '▶ ' + esc(fmtTime(win.start)) + ' - ' + esc(fmtTime(win.end)) + '</button>';
                  }).join('') + '</div>' : '') +
                '</div></details>';
            }).join('') + '</div>';
        }).join('') + '</div></div>';
    }
    if (isVideo(item.name) && item.url) {
      html += '<div class="ws-card ws-player-card"><div class="ws-card-head"><b>原视频 / 阶段时间轴</b>' +
        '<span class="ws-muted">点击阶段或关键帧跳转</span></div>' +
        '<div class="ws-player-wrap"><video class="ws-video" controls preload="metadata" src="' +
        attr(item.url) + '"></video><div class="ws-timeline" data-ref="timeline"></div></div></div>';
    }
    if (decomposition) {
      var timeline = decomposition.stage_timeline && decomposition.stage_timeline.length
        ? decomposition.stage_timeline
        : (analysis.timeline && analysis.timeline.stage_timeline) || [];
      var frames = decomposition.frames || (analysis.timeline && analysis.timeline.frames) || [];
      if (timeline.length) {
        html += '<div class="ws-card"><div class="ws-card-head"><b>阶段拆解</b>' +
          '<span class="ws-muted">' + num(decomposition.duration_s || 0) + 's · ' +
          num(decomposition.n_shots || 0, 0) + ' 镜头 · ' + num(decomposition.n_segments || 0, 0) + ' 段</span>' +
          '</div><div class="ws-stages">' + timeline.map(function (stage) {
            var label = stage.label || stage.stage || '';
            return '<button class="ws-stage" type="button" data-seek="' + Number(stage.start || 0) + '">' +
              '<b>' + esc(stage.stage || '') + '</b><span>' + esc(label) + '</span>' +
              '<em>' + esc(fmtTime(stage.start)) + ' - ' + esc(fmtTime(stage.end)) + '</em></button>';
          }).join('') + '</div></div>';
      }
      if (frames.length) {
        html += '<div class="ws-card"><div class="ws-card-head"><b>关键帧</b>' +
          '<span class="ws-muted">' + frames.length + ' 帧 · 点击跳转视频</span></div><div class="ws-frames">' +
          frames.slice(0, 48).map(function (frame) {
            return '<button class="ws-frame" type="button" data-seek="' + Number(frame.t || 0) + '">' +
              '<img loading="lazy" alt="关键帧" src="' + attr(frame.url || '') + '">' +
              '<span>' + esc(fmtTime(frame.t)) + '</span></button>';
          }).join('') + '</div></div>';
      }
    }
    if (indicators.length) {
      html += '<div class="ws-card"><div class="ws-card-head"><b>指标明细（I1-I9）</b></div><div class="ws-indicators">' +
        indicators.map(function (indicator) {
          var value = normScore(indicator.score);
          return '<div class="ws-indicator"><span>' + esc(indicator.id || indicator.name || '') + '</span>' +
            '<div class="ws-bar"><i style="width:' + (value == null ? 0 : Math.max(0, Math.min(100, value))) + '%"></i></div>' +
            '<b>' + (value == null ? '—' : num(value)) + '</b></div>';
        }).join('') + '</div></div>';
    }
    html += '<div class="ws-result-foot"><span>生成于 ' +
      esc(timeLabel(analysis.generated_at || (item.analysis && item.analysis.updated_at))) +
      ' · 分析耗时 ' + (analysis.elapsed_ms ? (analysis.elapsed_ms / 1000).toFixed(1) + 's' : '—') + '</span>' +
      '<span>结果为多因子量化测量，不构成成交承诺</span></div>';
    return html + '</div>';
  }
  function groupAdvice(items) {
    var groups = { P0: [], P1: [], P2: [] };
    (items || []).forEach(function (item) {
      var priority = String(item.priority || 'P1').toUpperCase();
      if (!groups[priority]) priority = 'P1';
      groups[priority].push(item);
    });
    return groups;
  }
  function fmtTime(seconds) {
    var value = Number(seconds);
    if (!isFinite(value) || value < 0) return '00:00';
    var minute = Math.floor(value / 60);
    var second = Math.floor(value % 60);
    return ('0' + minute).slice(-2) + ':' + ('0' + second).slice(-2);
  }

  function fillTextPreview(root) {
    var preview = q(root, '[data-ref="textPreview"]');
    if (!preview || !state.selectedPath || !state.projectId) return;
    var token = ++state.textPreviewToken;
    var node = state.tree ? findNode(state.tree.root, state.selectedPath) : null;
    if (!node || node.size > 400 * 1024) { preview.textContent = '文件较大，请下载后查看。'; return; }
    var url = '/api/files?project=' + encodeURIComponent(state.projectId) +
      '&path=' + encodeURIComponent(state.selectedPath);
    fetch(url, { cache: 'no-store' }).then(function (response) {
      if (!response.ok) throw new Error('HTTP ' + response.status);
      return response.text();
    }).then(function (text) {
      if (token !== state.textPreviewToken) return;
      preview.textContent = text.length > 20000 ? text.slice(0, 20000) + '\n…（已截断）' : text;
    }).catch(function (error) {
      if (token !== state.textPreviewToken) return;
      preview.textContent = '读取失败：' + (error.message || error);
    });
  }
  function bindVideoTimeline(root) {
    // 若分析结果包含 timeline（无 decomposition 时的兜底），填入播放器下方
    var holder = q(root, '[data-ref="timeline"]');
    if (!holder || !state.result) return;
    var analysis = state.result.analysis || {};
    var timelineData = analysis.timeline || analysis.decomposition || {};
    var stages = timelineData.stage_timeline || [];
    if (!stages.length) { holder.innerHTML = ''; return; }
    holder.innerHTML = stages.map(function (stage) {
      return '<button class="ws-chip" type="button" data-seek="' + Number(stage.start || 0) + '">' +
        esc(stage.stage || '') + ' ' + esc(fmtTime(stage.start)) + '</button>';
    }).join('');
  }

  /* ------------------------------------------------------------------------ */
  /* 批量分析进度面板                                                          */
  /* ------------------------------------------------------------------------ */
  function renderJobBar(root) {
    var holder = q(root, '[data-ref="jobbar"]');
    if (!holder) return;
    // v3.1 客户版：不再显示批量分析进度条（拆解/索引状态在视频行内显示；provider 保留）
    if (!isProviderMode()) {
      holder.hidden = true;
      holder.innerHTML = '';
      return;
    }
    var job = state.job;
    if (!job || !state.jobVisible) {
      if (state.jobError) {
        holder.hidden = false;
        holder.innerHTML = '<div class="ws-job ws-job-error"><div class="ws-job-head"><b>' +
          copyText().jobTitle + '状态获取失败</b>' +
          '<div class="ws-job-actions"><button class="ws-btn ws-btn-sm" type="button" data-act="job-refresh">刷新</button>' +
          '<button class="ws-btn ws-btn-sm" type="button" data-act="job-hide">隐藏</button></div></div>' +
          '<div class="ws-muted">' + esc(state.jobError.message || '') + '</div></div>';
      } else {
        holder.hidden = true;
        holder.innerHTML = '';
      }
      return;
    }
    holder.hidden = false;
    var running = job.status === 'pending' || job.status === 'running';
    var statusText = {
      pending: '排队中', running: '进行中', done: '已完成', partial: '部分完成',
      failed: '失败', cancelled: '已取消'
    }[job.status] || job.status;
    var progress = Math.round((job.progress || 0) * 100);
    var currentName = job.current ? (job.current.name || job.current.path) : '';
    var stageText = job.current && job.current.stage === 'decomposing' ? '拆解中'
      : job.current && job.current.stage === 'scoring' ? '评分中' : '';
    var items = job.items || [];
    var html = '<div class="ws-job" data-status="' + attr(job.status) + '">' +
      '<div class="ws-job-head">' +
      '<div class="ws-job-title"><span class="ws-spinner' + (running ? '' : ' stop') + '"></span>' +
      '<b>' + esc(copyText().jobTitle) + '</b><span class="ws-job-status ws-status-' + attr(job.status) + '">' + esc(statusText) + '</span>' +
      '<span class="ws-muted">' + (job.project_name ? esc(job.project_name) + ' · ' : '') +
      (job.total || 0) + ' 个文件</span></div>' +
      '<div class="ws-job-actions">' +
      (running ? '<button class="ws-btn ws-btn-sm" type="button" data-act="job-cancel">取消任务</button>' : '') +
      (job.can_retry ? '<button class="ws-btn ws-btn-sm primary" type="button" data-act="job-retry">重试失败项（' +
        (job.failed || 0) + '）</button>' : '') +
      '<button class="ws-btn ws-btn-sm" type="button" data-act="job-refresh">刷新</button>' +
      '<button class="ws-icon-btn" type="button" data-act="job-hide" aria-label="隐藏进度面板">' + icon('close') + '</button>' +
      '</div></div>' +
      '<div class="ws-job-progress"><div class="ws-bar"><i style="width:' + progress + '%"></i></div>' +
      '<span class="ws-job-pct">' + progress + '%</span></div>' +
      '<div class="ws-job-meta">' +
      '<span class="ok">完成 ' + (job.done || 0) + '</span>' +
      '<span class="bad">失败 ' + (job.failed || 0) + '</span>' +
      (job.pending ? '<span>等待 ' + job.pending + '</span>' : '') +
      (JobRunningCount(job) ? '<span>进行中 ' + JobRunningCount(job) + '</span>' : '') +
      (job.elapsed_ms != null ? '<span>耗时 ' + (job.elapsed_ms / 1000).toFixed(1) + 's</span>' : '') +
      (currentName ? '<span class="ws-job-current">' +
        (stageText ? esc(stageText) + '：' : '正在处理：') + esc(currentName) + '</span>' : '') +
      '</div>' +
      (job.message ? '<div class="ws-job-message">' + esc(job.message) + '</div>' : '') +
      '<div class="ws-job-items">' + items.slice(0, 24).map(function (item) {
        var label = {
          pending: '等待', decomposing: '拆解中', scoring: '评分中', done: '完成',
          failed: '失败', cancelled: '已取消', skipped: '跳过'
        }[item.status] || item.status;
        var tier = item.analysis && tierText(item.analysis.tier) ? ' ' + tierText(item.analysis.tier) : '';
        return '<div class="ws-job-item" title="' + attr(item.path || '') + '">' +
          '<span class="ws-job-item-status s-' + attr(item.status) + '">' + esc(label) + '</span>' +
          '<span class="ws-job-item-name">' + esc(item.name || item.path || '') + '</span>' +
          '<span class="ws-job-item-meta">' + (item.error ? esc(item.error.message || '失败') : esc(tier)) + '</span>' +
          '</div>';
      }).join('') + (items.length > 24 ? '<div class="ws-muted ws-job-more">还有 ' +
        (items.length - 24) + ' 项…</div>' : '') + '</div></div>';
    holder.innerHTML = html;
  }
  function JobRunningCount(job) {
    return (job.decomposing || 0) + (job.scoring || 0) + (job.running || 0);
  }

  /* --------------------------- 导入进度面板 ------------------------------- */
  function renderUploadPanel(root) {
    var holder = q(root, '[data-ref="progress"]');
    if (!holder) return;
    var up = state.upload;
    if (!up.visible) { holder.hidden = true; holder.innerHTML = ''; return; }
    holder.hidden = false;
    var total = Math.max(up.total || 0, up.queue.length || 0);
    var settled = (up.done || 0) + (up.failed || 0) + (up.duplicate || 0);
    var progress = total ? Math.round((settled / total) * 100) : 0;
    var skipped = up.skippedList || [];
    var failedItems = up.queue.filter(function (item) { return item.status === 'failed'; });
    var html = '<div class="ws-upload">' +
      '<div class="ws-upload-head"><div class="ws-upload-title">' +
      '<span class="ws-spinner' + (up.active ? '' : ' stop') + '"></span>' +
      '<b>' + (up.active ? '正在导入' : '导入结果') + '</b>' +
      '<span class="ws-muted">' + settled + '/' + total + ' 个文件</span></div>' +
      '<div class="ws-upload-actions">' +
      (up.active ? '<button class="ws-btn ws-btn-sm" type="button" data-act="upload-cancel">取消</button>' : '') +
      '<button class="ws-icon-btn" type="button" data-act="upload-close" aria-label="关闭导入面板">' + icon('close') + '</button>' +
      '</div></div>' +
      '<div class="ws-bar"><i style="width:' + progress + '%"></i></div>' +
      '<div class="ws-upload-meta">' +
      '<span class="ok">成功 ' + (up.done || 0) + '</span>' +
      '<span class="warn">去重 ' + (up.duplicate || 0) + '</span>' +
      '<span class="bad">失败 ' + (up.failed || 0) + '</span>' +
      (up.skipped ? '<span class="muted">跳过 ' + up.skipped + '</span>' : '') +
      '</div>';
    if (up.active && up.current) {
      html += '<div class="ws-upload-current"><span class="mono">' + esc(up.current.rel) + '</span>' +
        '<span>' + Math.round((up.current.progress || 0) * 100) + '%</span></div>';
    }
    if (failedItems.length) {
      html += '<div class="ws-upload-errors">' + failedItems.slice(0, 6).map(function (item) {
        return '<div class="ws-upload-error"><span class="mono">' + esc(item.rel) + '</span>' +
          '<em>' + esc((item.error && item.error.message) || '上传失败') + '</em></div>';
      }).join('') + (failedItems.length > 6 ? '<div class="ws-muted">还有 ' + (failedItems.length - 6) +
        ' 个失败文件…</div>' : '') +
        '<div class="ws-upload-actions">' +
        '<button class="ws-btn ws-btn-sm primary" type="button" data-act="upload-retry">重试失败项</button>' +
        '<button class="ws-btn ws-btn-sm" type="button" data-act="upload-overwrite">覆盖重试</button>' +
        '</div></div>';
    }
    if (skipped.length) {
      html += '<div class="ws-upload-skipped"><b>已跳过 ' + skipped.length + ' 个：</b>' +
        skipped.slice(0, 4).map(function (item) {
          return '<span class="mono">' + esc(item.rel) + '（' + esc(item.reason) + '）</span>';
        }).join('') + (skipped.length > 4 ? ' …' : '') + '</div>';
    }
    html += '</div>';
    holder.innerHTML = html;
  }

  /* ======================================================================== */
  /* 拖拽导入                                                                  */
  /* ======================================================================== */
  function bindDropZone(root, projectGetter) {
    var counter = 0;
    function overlay() {
      var record = findMount('main');
      return record ? q(record.root, '[data-ref="dropOverlay"]') : null;
    }
    function showOverlay() {
      var node = overlay();
      if (node) node.hidden = false;
      root.classList.add('ws-dragging');
    }
    function hideOverlay() {
      var node = overlay();
      if (node) node.hidden = true;
      root.classList.remove('ws-dragging');
    }
    root.addEventListener('dragenter', function (event) {
      if (!event.dataTransfer || Array.prototype.indexOf.call(event.dataTransfer.types || [], 'Files') < 0) return;
      event.preventDefault();
      counter++;
      if (!projectGetter()) { showOverlay(); return; }
      showOverlay();
    });
    root.addEventListener('dragover', function (event) {
      if (!event.dataTransfer || Array.prototype.indexOf.call(event.dataTransfer.types || [], 'Files') < 0) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = 'copy';
      showOverlay();
    });
    root.addEventListener('dragleave', function (event) {
      event.preventDefault();
      counter = Math.max(0, counter - 1);
      if (counter === 0) hideOverlay();
    });
    root.addEventListener('drop', function (event) {
      event.preventDefault();
      counter = 0;
      hideOverlay();
      if (!projectGetter()) {
        uiToast('warn', '请先选择「我的视频」', '导入的文件需要归属到一个视频库');
        openNewProject();
        return;
      }
      handleDrop(event);
    });
  }
  function handleDrop(event) {
    var dataTransfer = event.dataTransfer;
    if (!dataTransfer) return;
    if (!state.projectId) { openNewProject(); return; }
    var items = dataTransfer.items;
    var canUseEntry = items && items.length && typeof items[0].webkitGetAsEntry === 'function';
    if (canUseEntry) {
      var promises = [];
      for (var i = 0; i < items.length; i++) {
        var item = items[i];
        if (item.kind !== 'file') continue;
        var entry = item.webkitGetAsEntry && item.webkitGetAsEntry();
        if (entry) promises.push(scanEntry(entry, ''));
      }
      if (promises.length) {
        uiToast('info', '正在读取文件夹…', '浏览器正在递归遍历目录');
        Promise.all(promises).then(function (groups) {
          var entries = flatten(groups);
          if (!entries.length) { uiToast('warn', '没有读到文件', '请尝试「导入文件夹」按钮兜底'); return; }
          startUpload(entries);
        }).catch(function (error) {
          uiToast('err', '读取文件夹失败', (error && error.message) || String(error));
        });
        return;
      }
    }
    var files = Array.prototype.slice.call(dataTransfer.files || []);
    if (files.length) startUpload(files.map(function (file) { return { file: file, rel: file.name }; }));
  }
  function scanEntry(entry, prefix) {
    return new Promise(function (resolve) {
      if (!entry) { resolve([]); return; }
      if (entry.isFile) {
        entry.file(function (file) {
          resolve([{ file: file, rel: prefix + (file.name || entry.name) }]);
        }, function () { resolve([]); });
        return;
      }
      if (entry.isDirectory) {
        var reader = entry.createReader();
        var all = [];
        (function readBatch() {
          reader.readEntries(function (batch) {
            if (!batch || !batch.length) {
              var children = all.slice();
              var tasks = children.map(function (child) {
                return scanEntry(child, prefix + entry.name + '/');
              });
              Promise.all(tasks).then(function (groups) { resolve(flatten(groups)); });
              return;
            }
            all = all.concat(Array.prototype.slice.call(batch));
            readBatch();
          }, function () { resolve([]); });
        })();
        return;
      }
      resolve([]);
    });
  }
  function maxUploadBytes() { return CFG.maxFileMB * 1024 * 1024; }
  function existingTreeFile(rel) {
    return state.tree && state.tree.root ? findNode(state.tree.root, rel) : null;
  }
  function startUpload(entries) {
    if (!state.projectId) { openNewProject(); return; }
    var up = state.upload;
    var batch = [];
    var skipped = [];
    up.total = 0;
    up.done = 0;
    up.failed = 0;
    up.duplicate = 0;
    up.skipped = 0;
    up.skippedList = [];
    up.errors = [];
    up.uploadedPaths = [];
    entries.forEach(function (entry) {
      var rel = String(entry.rel || (entry.file && entry.file.name) || '').replace(/\\/g, '/');
      rel = rel.replace(/^\.\//, '').replace(/^\//, '');
      var ext = extOf(rel);
      if (CFG.allowedExts.indexOf(ext) < 0) {
        skipped.push({ rel: rel, reason: '不支持的类型' });
        return;
      }
      var file = entry.file;
      if (!file) { skipped.push({ rel: rel, reason: '文件不可读' }); return; }
      if (file.size > maxUploadBytes()) {
        skipped.push({ rel: rel, reason: '超过 ' + CFG.maxFileMB + 'MB 上限' });
        return;
      }
      var dup = batch.some(function (row) {
        return row.rel === rel && row.file.size === file.size;
      });
      if (dup && !entry.autoAnalyze) { skipped.push({ rel: rel, reason: '本批次重复' }); return; }
      var existing = existingTreeFile(rel);
      if (existing && existing.size === file.size && !entry.autoAnalyze) {
        skipped.push({ rel: rel, reason: '我的视频里已有相同文件' });
        return;
      }
      batch.push({
        rel: rel, file: file, status: 'queued', progress: 0,
        scriptId: entry.scriptId || '',
        autoAnalyze: !!(entry.autoAnalyze || isVideo(rel) || /\.zip$/i.test(rel)),
        autoIndex: isVideo(rel) && entry.autoIndex !== false,
        title: entry.title || ''
      });
    });
    up.skipped = skipped.length;
    up.skippedList = skipped;
    up.total = batch.length;
    up.queue = up.queue.concat(batch);
    up.running = true;
    up.cancelRequested = false;
    up.visible = true;
    if (up.hideTimer) { clearTimeout(up.hideTimer); up.hideTimer = null; }
    renderAll('upload');
    if (skipped.length) {
      uiToast('warn', '已跳过 ' + skipped.length + ' 个文件', skipped.slice(0, 3).map(function (item) {
        return item.rel + '（' + item.reason + '）';
      }).join('；'));
    }
    if (!batch.length) { finishUploads(); return; }
    pumpUploads();
  }
  function pickQueued() {
    for (var i = 0; i < state.upload.queue.length; i++) {
      if (state.upload.queue[i].status === 'queued') return state.upload.queue[i];
    }
    return null;
  }
  function pumpUploads() {
    var up = state.upload;
    if (!state.projectId) return;
    while (up.active < CFG.uploadConcurrency) {
      var next = pickQueued();
      if (!next) break;
      launchUpload(next);
    }
    if (up.active === 0 && !pickQueued()) finishUploads();
  }
  function launchUpload(item) {
    var up = state.upload;
    item.status = 'uploading';
    up.active++;
    up.current = item;
    item.progress = 0;
    renderAll('upload');
    uploadFile(state.projectId, item.rel, item.file, !!item.overwrite, function (loaded, total) {
      item.progress = total ? loaded / total : 0;
      renderAll('upload');
    }, {
      scriptId: item.scriptId || '',
      autoAnalyze: !!item.autoAnalyze
    }).then(function (data) {
      if (data && data.duplicate) {
        item.status = 'duplicate';
        up.duplicate++;
      } else {
        item.status = 'done';
        up.done++;
        up.uploadedPaths.push(item.rel);
        if (/\.zip$/i.test(item.rel) && data && (data.unpacked || data.extracted || data.zip)) {
          var unpack = data.unpacked || data.extracted || data.zip || {};
          var parts = [];
          if (unpack.videos != null) parts.push('视频 ' + unpack.videos);
          if (unpack.texts != null) parts.push('文本 ' + unpack.texts);
          if (unpack.images != null) parts.push('图片 ' + unpack.images);
          if (unpack.keyframes != null) parts.push('关键帧 ' + unpack.keyframes);
          uiToast('ok', '素材包已导入', parts.length ? parts.join(' · ') : '已自动识别并拆解');
          refreshTree();
          refreshProjectStats();
          if (state.projectId) loadVideos(state.projectId, { silent: true });
        }
      }
      item.result = data;
      if (item.scriptId) {
        handleShotUploadResult(item, data || {});
      }
    }).catch(function (error) {
      if (error && error.code === 'ABORTED') {
        item.status = 'cancelled';
      } else {
        item.status = 'failed';
        item.error = error;
        item.canOverwrite = !!(error && (error.code === 'FILE_EXISTS' || error.status === 409));
        up.failed++;
      }
    }).then(function () {
      up.active = Math.max(0, up.active - 1);
      up.current = up.active > 0 ? up.current : null;
      renderAll('upload');
      pumpUploads();
    });
  }
  function finishUploads() {
    var up = state.upload;
    if (up.active > 0) return;
    if (up.running) {
      up.running = false;
      var hasErrors = up.failed > 0;
      var message = (up.done ? up.done + ' 个成功' : '') +
        (up.duplicate ? '，' + up.duplicate + ' 个重复' : '') +
        (up.failed ? '，' + up.failed + ' 个失败' : '');
      if (up.done || up.duplicate) {
        uiToast(hasErrors ? 'warn' : 'ok', '导入完成', message || '没有文件被导入');
        refreshTree();
        refreshProjectStats();
        // R7：批量上传（含视频+文案/关键帧/特征）落盘后统一补触发一次素材索引（幂等，吸收 sidecar）
        ensureIndexesAfterUpload();
      } else if (hasErrors) {
        uiToast('err', '导入失败', message);
      }
      // 无失败时 4 秒后自动隐藏
      if (!hasErrors) {
        if (up.hideTimer) clearTimeout(up.hideTimer);
        up.hideTimer = setTimeout(function () {
          state.upload.visible = false;
          state.upload.queue = [];
          renderAll('upload');
        }, 4000);
      }
    }
    renderAll('upload');
  }
  function cancelUploads() {
    var up = state.upload;
    up.cancelRequested = true;
    up.xhrs.forEach(function (xhr) { try { xhr.abort(); } catch (e) { /* noop */ } });
    up.xhrs = [];
    up.queue.forEach(function (item) {
      if (item.status === 'queued') item.status = 'cancelled';
    });
    uiToast('info', '已取消导入', '已完成/已上传的文件会保留');
    finishUploads();
  }
  function retryFailedUploads(overwrite) {
    var up = state.upload;
    var failed = up.queue.filter(function (item) { return item.status === 'failed'; });
    if (!failed.length) { uiToast('info', '没有失败的文件', '无需重试'); return; }
    failed.forEach(function (item) {
      item.status = 'queued';
      item.progress = 0;
      item.error = null;
      if (overwrite) item.overwrite = true;
    });
    up.failed = Math.max(0, up.failed - failed.length);
    up.running = true;
    up.visible = true;
    if (up.hideTimer) { clearTimeout(up.hideTimer); up.hideTimer = null; }
    renderAll('upload');
    pumpUploads();
  }
  function handleShotUploadResult(item, data) {
    refreshTree();
    loadScriptVideos(state.projectId);
    var auto = (data && data.auto_analyze) || {};
    if (auto.error) {
      uiToast('warn', '成片已上传，但自动分析未启动',
        (auto.error.message || '可手动点「分析」'));
      return;
    }
    if (auto.job_id) {
      uiToast('info', '成片已上传，正在自动分析', '进度在下方显示，完成后可查看诊断');
      attachJob(auto.job_id, { silent: true });
    } else {
      uiToast('ok', '成片已上传', '可在「我的视频」里点这条查看分析');
    }
  }
  function hideUploadPanel() {
    state.upload.visible = false;
    if (state.upload.active === 0) state.upload.queue = [];
    renderAll('upload');
  }

  /* ======================================================================== */
  /* Round4 · 脚本 ↔ 我的视频 衔接                                              */
  /* ======================================================================== */
  function loadScriptVideos(pid) {
    if (!pid) { state.scriptVideos = []; return; }
    state.scriptVideosLoading = true;
    api.scriptVideos(pid).then(function (data) {
      if (pid !== state.projectId) return;
      state.scriptVideos = (data && data.videos) || [];
      state.scriptVideosLoading = false;
      renderAll('scripts');
    }).catch(function () {
      state.scriptVideosLoading = false;
      state.scriptVideos = [];
      renderAll('scripts');
    });
  }
  function safeFileName(text) {
    return String(text || '').replace(/[\\/:*?"<>|\r\n\t]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60);
  }
  function uploadShotForScript(options) {
    if (!state.projectId) { toast('warn', '请先选择「我的视频」', ''); return; }
    var input = document.createElement('input');
    input.type = 'file';
    input.accept = 'video/*';
    input.setAttribute('aria-hidden', 'true');
    input.style.display = 'none';
    document.body.appendChild(input);
    input.addEventListener('change', function () {
      var file = input.files && input.files[0];
      try { input.remove(); } catch (e) { /* noop */ }
      if (!file) return;
      var ext = extOf(file.name) || '.mp4';
      var rel = '成片/' + (safeFileName(options.title) || '成片视频') + ext;
      uiToast('info', '正在上传成片…', '上传完成后会自动开始分析');
      startUpload([{
        file: file, rel: rel, scriptId: options.scriptId || '',
        autoAnalyze: true, title: options.title || ''
      }]);
    });
    input.click();
  }
  function openScriptRaw(path) {
    if (!state.projectId || !path) return;
    api.item(state.projectId, path).then(function (item) {
      var script = (item.script_video && item.script_video.script) || {};
      uiModal({
        title: '脚本 JSON（服务商视图）',
        body: '<pre class="ws-text-preview" style="max-height:52vh">' +
          esc(JSON.stringify(script, null, 2)) + '</pre>',
        footer: '<button class="ws-btn" type="button" data-close="1">关闭</button>'
      });
    }).catch(function (error) {
      uiToast('err', '读取脚本失败', (error && error.message) || String(error));
    });
  }
  /**
   * 脚本工作台 → 我的视频：保存脚本为「待拍摄」条目（公开 API，供 frontend 调用）。
   * @param {{script:Object, brief?:Object, title?:string, scriptId?:string, projectId?:string}} input
   */
  function saveScriptVideo(input) {
    input = input || {};
    var script = input.script || {};
    var meta = script.meta || {};
    var brief = input.brief || script.brief_snapshot || null;
    var title = input.title || meta.title || script.title || '我的推广视频';
    var scriptId = input.scriptId || script.script_id || meta.script_id || '';
    var body = {
      script: script,
      brief: brief,
      title: title,
      script_id: scriptId,
      create_project: true
    };
    if (input.projectId) body.project_id = input.projectId;
    state.scriptSaving = true;
    return api.saveScriptVideo(body).then(function (data) {
      state.scriptSaving = false;
      var project = (data && data.project) || {};
      uiToast('ok', data && data.updated ? '脚本已更新到「我的视频」' : '已保存到「我的视频」',
        '拍完点「上传成片」，会自动分析并给出诊断');
      if (project.id) {
        var exists = state.projects.some(function (row) { return row.id === project.id; });
        if (!exists) {
          state.projects.unshift({ id: project.id, name: project.name || '我的视频', stats: {} });
        }
        state.projectId = project.id;
        storeSet('lastProject', project.id);
        renderAll('project');
        loadTree(project.id, { silent: true });
        loadProjects({ silent: true });
      }
      return data;
    }).catch(function (error) {
      state.scriptSaving = false;
      uiToast('err', '保存到「我的视频」失败', (error && error.message) || String(error));
      throw error;
    });
  }
  function ensureCustomerDefaultProject() {
    if (isProviderMode() || state.projects.length || state._creatingDefaultProject) return;
    state._creatingDefaultProject = true;
    api.createProject({ name: '我的视频', note: '我的视频（自动创建）' }).then(function () {
      state._creatingDefaultProject = false;
      loadProjects({ silent: true });
    }).catch(function () {
      state._creatingDefaultProject = false;
    });
  }
  function bindScriptEvents() {
    if (state._scriptEventsBound) return;
    state._scriptEventsBound = true;
    document.addEventListener('lf:script:saved', function (event) {
      var detail = (event && event.detail) || null;
      if (!detail || !detail.script) return;
      if (state.scriptSaving) return;
      saveScriptVideo(detail).catch(function () { /* 已 toast */ });
    });
  }

  /* ======================================================================== */
  /* Round6 · 我的视频（视频库）：列表 / 状态 / 诊断入口 / 播放修复 / 版本徽标   */
  /*   IA v3：顶部精简上传区 + 3 统计；行 = 首帧/文件名/时长/状态/诊断时间       */
  /*          [诊断]（唯一主操作）+ [播放] + [更多]；诊断 → #/diagnose?video=    */
  /* ======================================================================== */
  var VIDEO_STATUS = {
    undiagnosed: '未诊断',
    diagnosing: '诊断中',
    diagnosed: '已诊断',
    new_version: '有新版本'
  };

  function simpleHash(text) {
    var value = String(text || '');
    var hash1 = 0x811c9dc5;
    for (var i = 0; i < value.length; i++) {
      hash1 ^= value.charCodeAt(i);
      hash1 = (hash1 * 0x01000193) >>> 0;
    }
    return ('00000000' + hash1.toString(16)).slice(-8);
  }
  function videoIdFallback(projectId, path) {
    return 'vid_' + (simpleHash(String(projectId || '') + '|' + String(path || '')) +
      simpleHash(String(path || '') + '|' + String(projectId || ''))).slice(0, 12);
  }
  function fmtDuration(seconds) {
    var value = Number(seconds);
    if (!isFinite(value) || value <= 0) return '';
    var total = Math.round(value);
    var minute = Math.floor(total / 60);
    var second = total % 60;
    return minute + ':' + ('0' + second).slice(-2);
  }
  function normalizeVideoStatus(rawStatus, hasNewVersion) {
    var status = String(rawStatus || '').toLowerCase();
    if (hasNewVersion) return 'new_version';
    if (status === 'new_version' || status === 'new' || status === 'has_new_version') return 'new_version';
    if (status === 'diagnosing' || status === 'running' || status === 'analyzing' || status === 'pending') {
      return status === 'pending' ? 'undiagnosed' : 'diagnosing';
    }
    if (status === 'diagnosed' || status === 'done' || status === 'complete') return 'diagnosed';
    return 'undiagnosed';
  }
  var INDEX_STATUS_LABEL = {
    uploaded: '等待拆解',
    indexing: '拆解中',
    indexed: '索引完成',
    index_failed: '索引失败'
  };
  var INDEX_SOURCE_LABEL = {
    sidecar: '文案',
    asr: '口播识别',
    unavailable: '未识别'
  };
  function normalizeIndexStatus(rawStatus, video, summary) {
    var status = String(rawStatus || '').toLowerCase();
    if (status === 'indexed' || status === 'done' || status === 'ready' || status === 'cached') return 'indexed';
    if (status === 'indexing' || status === 'running' || status === 'processing' || status === 'pending') return 'indexing';
    if (status === 'index_failed' || status === 'failed' || status === 'error') return 'index_failed';
    if (status === 'uploaded' || status === 'queued') return 'uploaded';
    if (video && (video.has_index === true || video.indexed === true)) return 'indexed';
    if (summary && (summary.segments != null || summary.keyframes != null)) return 'indexed';
    return '';
  }
  function normalizeIndexSummary(raw) {
    if (!raw || typeof raw !== 'object') {
      return { segments: null, keyframes: null, transcriptSource: '', transcriptChars: null,
        asrConfidence: null, duration: null, indexedAt: null, url: '' };
    }
    var segments = null;
    if (raw.segments_n != null) segments = Number(raw.segments_n);
    else if (raw.segments != null) segments = typeof raw.segments === 'number' ? Number(raw.segments) : (raw.segments.length || null);
    else if (raw.timeline_n != null) segments = Number(raw.timeline_n);
    else if (Array.isArray(raw.timeline)) segments = raw.timeline.length;
    var keyframes = null;
    if (raw.keyframes_n != null) keyframes = Number(raw.keyframes_n);
    else if (raw.keyframes != null) keyframes = typeof raw.keyframes === 'number' ? Number(raw.keyframes) : (raw.keyframes.length || null);
    else if (raw.frames_n != null) keyframes = Number(raw.frames_n);
    var source = raw.transcript_source || raw.transcriptSource ||
      (raw.source && raw.source.transcript && raw.source.transcript.source) || '';
    source = String(source || '').toLowerCase();
    return {
      segments: isFinite(segments) && segments >= 0 ? segments : null,
      keyframes: isFinite(keyframes) && keyframes >= 0 ? keyframes : null,
      transcriptSource: source,
      transcriptChars: raw.transcript_chars != null ? Number(raw.transcript_chars) : null,
      asrConfidence: raw.asr_confidence != null ? Number(raw.asr_confidence) : null,
      duration: raw.duration_s != null ? Number(raw.duration_s) : null,
      indexedAt: raw.indexed_at || raw.indexedAt || null,
      url: raw.material_index_url || raw.url || ''
    };
  }
  function normalizeVideo(raw, projectId) {
    raw = raw && typeof raw === 'object' ? raw : {};
    var path = String(raw.path || raw.rel_path || '');
    var name = String(raw.name || Path_basename(path) || '视频');
    var videoId = String(raw.video_id || raw.videoId || raw.id || '') ||
      videoIdFallback(projectId, path);
    var latest = raw.latest_diagnosis && typeof raw.latest_diagnosis === 'object'
      ? raw.latest_diagnosis : (raw.latest && typeof raw.latest === 'object' ? raw.latest : null);
    var versions = Array.isArray(raw.versions) ? raw.versions : [];
    var hasNewVersion = !!(raw.has_new_version || raw.hasNewVersion ||
      (raw.status === 'new_version'));
    var status = normalizeVideoStatus(raw.status, hasNewVersion);
    var duration = raw.duration_s != null ? Number(raw.duration_s)
      : (raw.duration != null ? Number(raw.duration) : null);
    if (!isFinite(duration) || duration <= 0) duration = null;
    var score = null;
    if (latest) {
      if (latest.score != null) score = Number(latest.score);
      else if (latest.value != null) score = Number(latest.value);
    }
    var level = latest ? (latest.level_label || latest.level || '') : '';
    var diagnosedAt = raw.diagnosed_at || raw.diagnosedAt ||
      (latest && (latest.created_at || latest.createdAt)) || null;
    var version = raw.latest_version != null ? raw.latest_version
      : (latest && latest.version != null ? latest.version : (versions.length || null));
    var videoUrl = raw.video_url || raw.videoUrl || '';
    if (!videoUrl && path) videoUrl = api.assetUrl(projectId, path);
    var indexSummary = normalizeIndexSummary(raw.index_summary || (raw.index && raw.index.summary) ||
      raw.material_index_summary || null);
    var indexStatus = normalizeIndexStatus(
      raw.index_status || (raw.index && (raw.index.status || raw.index.index_status)) || '',
      raw, indexSummary);
    var sidecars = raw.__sidecars || raw.sidecars || null;
    return {
      videoId: videoId,
      projectId: raw.project_id || projectId,
      projectName: raw.project_name || '',
      projectIsDefault: !!raw.project_is_default,
      path: path,
      name: name,
      kind: raw.kind || 'video',
      sha256: raw.sha256 || '',
      size: raw.size != null ? Number(raw.size) : null,
      duration: duration,
      durationLabel: fmtDuration(duration),
      posterUrl: raw.poster_url || raw.posterUrl || null,
      videoUrl: videoUrl,
      status: status,
      statusLabel: VIDEO_STATUS[status] || '未诊断',
      hasNewVersion: hasNewVersion || status === 'new_version',
      diagnosedAt: diagnosedAt,
      latestDiagnosisId: raw.latest_diagnosis_id || (latest && latest.diagnosis_id) || null,
      version: version,
      versions: versions,
      score: isFinite(score) ? score : null,
      level: level,
      metric: latest && latest.metric ? latest.metric : '',
      indexStatus: indexStatus,
      indexStatusLabel: INDEX_STATUS_LABEL[indexStatus] || '',
      indexSummary: indexSummary,
      hasIndex: indexStatus === 'indexed' ||
        !!(indexSummary && ((Number(indexSummary.segments) || 0) > 0 ||
          (Number(indexSummary.keyframes) || 0) > 0)),
      sidecars: sidecars,
      source: raw.__source || 'api'
    };
  }
  function Path_basename(path) {
    var parts = String(path || '').split('/');
    return parts[parts.length - 1] || '';
  }
  function normalizeVideoList(data, projectId) {
    var rows = (data && (data.videos || data.items)) || [];
    if (!Array.isArray(rows)) rows = [];
    var seen = {};
    var out = [];
    rows.forEach(function (raw) {
      var video = normalizeVideo(raw, projectId);
      if (!video.path || seen[video.path]) return;
      seen[video.path] = true;
      out.push(video);
    });
    return sortVideos(out);
  }
  function sortVideos(rows) {
    var order = { new_version: 0, diagnosing: 1, undiagnosed: 2, diagnosed: 3 };
    return (rows || []).slice().sort(function (a, b) {
      var delta = (order[a.status] != null ? order[a.status] : 9) -
        (order[b.status] != null ? order[b.status] : 9);
      if (delta !== 0) return delta;
      var aTime = a.diagnosedAt ? new Date(a.diagnosedAt).getTime() : 0;
      var bTime = b.diagnosedAt ? new Date(b.diagnosedAt).getTime() : 0;
      if (aTime !== bTime) return bTime - aTime;
      return String(a.path).localeCompare(String(b.path));
    });
  }
  function videosFromTreeData(tree, projectId) {
    var root = tree && tree.root;
    if (!root) return [];
    var files = [];
    var dirs = {};
    (function walk(node) {
      var key = node.path || '';
      dirs[key] = dirs[key] || [];
      (node.children || []).forEach(function (child) {
        dirs[key].push(child);
        if (child.type === 'dir') { walk(child); return; }
        if (!(isVideo(child.name) || (isText(child.name) && child.role !== 'transcript'))) return;
        files.push(child);
      });
    })(root);
    function countImages(node) {
      var count = 0;
      (node.children || []).forEach(function (child) {
        if (child.type === 'dir') count += countImages(child);
        else if (isImage(child.name)) count += 1;
      });
      return count;
    }
    function sidecarsFor(node) {
      var dirPath = node.path.indexOf('/') >= 0 ? node.path.slice(0, node.path.lastIndexOf('/')) : '';
      var siblings = dirs[dirPath] || [];
      var sidecars = { transcriptFiles: [], keyframeCount: 0, featuresFile: null, indexFile: null, indexFileName: '' };
      siblings.forEach(function (sib) {
        if (sib.type === 'dir') {
          if (/keyframe|frames|关键帧/i.test(String(sib.name || ''))) sidecars.keyframeCount += countImages(sib);
          return;
        }
        var lower = String(sib.name || '').toLowerCase();
        if (/\.(txt|srt)$/.test(lower)) sidecars.transcriptFiles.push(sib.name);
        else if (lower === 'features.json') sidecars.featuresFile = sib.name;
        else if (/material_index/.test(lower)) { sidecars.indexFile = true; sidecars.indexFileName = sib.name; }
        else if (isImage(sib.name)) sidecars.keyframeCount += 1;
      });
      return sidecars;
    }
    var rows = files.map(function (node) {
      var analysis = node.analysis || {};
      var status = 'undiagnosed';
      if (analysis.status === 'decomposing' || analysis.status === 'scoring') status = 'diagnosing';
      else if (analysis.status === 'done') status = 'diagnosed';
      var tierValue = tierText(analysis.tier);
      var sidecars = isVideo(node.name) ? sidecarsFor(node) : null;
      return normalizeVideo({
        video_id: videoIdFallback(projectId, node.path),
        path: node.path,
        name: nodeDisplayName(node),
        kind: node.kind,
        size: node.size,
        duration_s: null,
        poster_url: null,
        video_url: node.url || api.assetUrl(projectId, node.path),
        status: status,
        diagnosed_at: analysis.status === 'done' ? analysis.updated_at : null,
        latest_diagnosis: analysis.status === 'done' ? {
          score: analysis.score, level_label: tierValue ? tierValue + ' ' + (analysis.tier_label || '') : (analysis.tier_label || ''),
          created_at: analysis.updated_at
        } : null,
        __sidecars: sidecars,
        __source: 'tree'
      }, projectId);
    });
    return sortVideos(rows);
  }
  function filterDisplayVideos(rows) {
    var list = rows || [];
    var videoRows = list.filter(function (row) { return isVideo(row.name) || row.kind === 'video'; });
    // 有视频时：同目录散落的口播文案/关键帧是素材索引的一部分，不单独占一行；
    // 只有纯素材包（解包后无视频）时才展示文本/图片素材行。
    return videoRows.length ? videoRows : list;
  }
  function rebuildVideoIndex() {
    var index = {};
    (state.videos || []).forEach(function (video) { index[video.videoId] = video; });
    state.videoIndex = index;
  }
  function videoStats() {
    var rows = state.videos || [];
    var stats = state.videosStats || null;
    if (state.videosSource === 'api' && stats) {
      var total = stats.videos != null ? Number(stats.videos) : rows.length;
      var diagnosed = stats.diagnosed != null ? Number(stats.diagnosed) : 0;
      var pending = stats.pending != null ? Number(stats.pending) : Math.max(0, total - diagnosed);
      return {
        total: total, diagnosed: diagnosed, pending: pending,
        newVersion: stats.new_version != null ? Number(stats.new_version) : 0
      };
    }
    var diagnosedCount = rows.filter(function (video) {
      return video.status === 'diagnosed' || video.status === 'new_version';
    }).length;
    return {
      total: rows.length,
      diagnosed: diagnosedCount,
      pending: Math.max(0, rows.length - diagnosedCount),
      newVersion: rows.filter(function (video) { return video.hasNewVersion; }).length
    };
  }
  /* ---------------- Round7 素材索引：子项 / 状态 / 展开预览 / 自动触发 ---------------- */
  function videoById(videoId) {
    var id = String(videoId || '');
    if (!id) return null;
    if (state.videoIndex[id]) return state.videoIndex[id];
    for (var i = 0; i < (state.videos || []).length; i++) {
      if (state.videos[i].videoId === id) return state.videos[i];
    }
    return null;
  }
  function isVideoDeleted(video) {
    if (!video) return false;
    if (video.videoId && state.deletedVideoIds[video.videoId]) return true;
    if (video.path && state.deletedVideoPaths[video.path]) return true;
    if (video.name && state.deletedVideoNames[video.name]) return true;
    return false;
  }
  function formatIndexSeconds(value) {
    var seconds = Number(value);
    if (!isFinite(seconds) || seconds < 0) return '00:00';
    var total = Math.floor(seconds);
    return ('0' + Math.floor(total / 60)).slice(-2) + ':' + ('0' + (total % 60)).slice(-2);
  }
  function countIndexKeyframes(index) {
    if (!index) return 0;
    var summary = normalizeIndexSummary(index.summary);
    if (summary.keyframes != null) return summary.keyframes;
    var count = 0;
    var timeline = Array.isArray(index.timeline) ? index.timeline : [];
    timeline.forEach(function (segment) {
      var frames = segment && segment.visual && segment.visual.keyframes;
      if (Array.isArray(frames)) count += frames.length;
    });
    return count;
  }
  function indexSummaryText(video) {
    if (video && video.indexStatus === 'indexing') {
      return '正在拆解，完成后显示口播分段与关键帧';
    }
    var summary = (video && video.indexSummary) || {};
    var parts = [];
    if (summary.segments != null) parts.push('口播分段 ' + summary.segments + ' 段');
    if (summary.keyframes != null) parts.push('关键帧 ' + summary.keyframes + ' 张');
    if (summary.transcriptSource) {
      parts.push(INDEX_SOURCE_LABEL[summary.transcriptSource] || '文本');
    }
    if (!parts.length && video && video.sidecars) {
      var side = video.sidecars;
      if ((side.transcriptFiles || []).length) parts.push('口播文案 ' + side.transcriptFiles.length);
      if (side.keyframeCount) parts.push('关键帧 ' + side.keyframeCount + ' 张');
      if (side.featuresFile) parts.push('画面特征');
      if (side.indexFile) parts.push('索引文件');
    }
    return parts.join(' · ');
  }
  function videoIndexLineHtml(video) {
    var status = video.indexStatus || '';
    var summaryText = indexSummaryText(video);
    var expanded = !!state.indexExpanded[video.videoId];
    var chip = '';
    if (status === 'indexing') {
      chip = '<span class="ws-idx-chip is-indexing"><span class="ws-spinner ws-spinner-xs"></span>拆解中</span>';
    } else if (status === 'indexed') {
      chip = '<span class="ws-idx-chip is-indexed">' + icon('check', 11) + '索引完成</span>';
    } else if (status === 'index_failed') {
      chip = '<span class="ws-idx-chip is-failed">' + icon('alert', 11) + '索引失败</span>' +
        '<button class="ws-idx-retry" type="button" data-act="retry-index" data-video-id="' +
        attr(video.videoId) + '">' + icon('retry', 11) + '重试</button>';
    } else if (status === 'uploaded') {
      chip = '<span class="ws-idx-chip is-waiting">等待拆解</span>';
    } else if (summaryText) {
      chip = '<span class="ws-idx-chip is-waiting">素材已就绪</span>';
    }
    if (!chip && !summaryText && !expanded) return '';
    return '<div class="ws-idxline">' + chip +
      (summaryText ? '<span class="ws-idxsum">' + esc(summaryText) + '</span>' : '') +
      '<button class="ws-idx-toggle' + (expanded ? ' is-open' : '') + '" type="button" ' +
      'data-act="toggle-index" data-video-id="' + attr(video.videoId) + '" ' +
      'aria-expanded="' + (expanded ? 'true' : 'false') + '">' + icon('chevron', 12) +
      '素材索引</button></div>';
  }
  function indexSubitemsHtml(video, index) {
    var summary = normalizeIndexSummary((index && index.summary) || video.indexSummary || {});
    var metrics = (index && index.metrics) || {};
    var sidecars = video.sidecars || null;
    var segments = summary.segments != null ? summary.segments
      : (metrics.segments_n != null ? Number(metrics.segments_n) : null);
    var keyframes = summary.keyframes != null ? summary.keyframes : countIndexKeyframes(index);
    if (!keyframes && sidecars && sidecars.keyframeCount) keyframes = sidecars.keyframeCount;
    var sourceLabel = summary.transcriptSource
      ? (INDEX_SOURCE_LABEL[summary.transcriptSource] || '文本') : '';
    if (!sourceLabel && sidecars && (sidecars.transcriptFiles || []).length) sourceLabel = '文案';
    var items = [];
    items.push('<span class="ws-idx-item">' + icon('video', 13) + esc(video.name) + '</span>');
    items.push('<span class="ws-idx-item' + (segments == null ? ' is-missing' : '') + '">' +
      icon('text', 13) + '口播分段' +
      (segments != null ? '（' + segments + ' 段）' : '（待生成）') + '</span>');
    items.push('<span class="ws-idx-item' + (!keyframes ? ' is-missing' : '') + '">' +
      icon('image', 13) + '关键帧' + (keyframes ? '（' + keyframes + ' 张）' : '（待生成）') + '</span>');
    items.push('<span class="ws-idx-item">' + icon('json', 13) + '索引文件</span>');
    if (sourceLabel) items.push('<span class="ws-idx-item ws-idx-source">文字来源：' + esc(sourceLabel) + '</span>');
    return '<div class="ws-idx-subitems">' + items.join('') + '</div>';
  }
  function timelineIndexHtml(index) {
    var timeline = Array.isArray(index && index.timeline) ? index.timeline : [];
    if (!timeline.length) return '';
    var roleLabels = { hook: '钩子', product: '产品', proof: '证明', mechanism: '机制', cta: 'CTA' };
    var items = timeline.slice(0, 40).map(function (segment) {
      segment = segment || {};
      var transcript = segment.transcript || {};
      var text = transcript.text || segment.text || '';
      var visual = segment.visual || {};
      var frames = Array.isArray(visual.keyframes) ? visual.keyframes.slice(0, 3) : [];
      var roleLabel = roleLabels[segment.role] || '';
      var summaryText = segment.summary || '';
      var body = '';
      if (summaryText) {
        body = '<p class="ws-idx-text">' + esc(summaryText) + '</p>';
      } else {
        if (text) body += '<p class="ws-idx-text">' + esc(text) + '</p>';
        if (visual.summary) {
          body += '<p class="ws-idx-visual">画面：' + esc(visual.summary) +
            (visual.shot_size ? ' · ' + esc(visual.shot_size) : '') + '</p>';
        }
      }
      return '<div class="ws-idx-seg">' +
        '<div class="ws-idx-seg-head">' +
        '<span class="ws-idx-time">' + formatIndexSeconds(segment.start) + '–' + formatIndexSeconds(segment.end) + '</span>' +
        (roleLabel ? '<span class="ws-idx-role">' + esc(roleLabel) + '</span>' : '') +
        '</div>' + body +
        (frames.length ? '<div class="ws-idx-frames">' + frames.map(function (frame) {
          var frameUrl = (frame && (frame.url || frame.src)) || '';
          return frameUrl ? '<img class="ws-idx-frame" loading="lazy" src="' + attr(frameUrl) +
            '" alt="关键帧 ' + formatIndexSeconds(frame.t) + '">' : '';
        }).join('') + '</div>' : '') +
        '</div>';
    }).join('');
    var more = timeline.length > 40
      ? '<div class="ws-idx-more">共 ' + timeline.length + ' 段，当前显示前 40 段</div>' : '';
    return '<div class="ws-idx-timeline">' + items + more + '</div>';
  }
  function videoIndexPanelHtml(video) {
    var cached = state.indexCache[video.videoId] || null;
    var index = cached ? (cached.index || null) : null;
    var loading = !!state.indexLoading[video.videoId];
    var error = state.indexErrors[video.videoId] || null;
    var body = '';
    if (loading) {
      body = '<div class="ws-idx-loading"><span class="ws-spinner"></span>正在读取素材索引…</div>';
    } else if (error) {
      body = '<div class="ws-idx-error">' + icon('alert', 14) +
        '<span>素材索引读取失败：' + esc(error.message || '稍后重试') + '</span>' +
        '<button class="ws-btn ws-btn-sm" type="button" data-act="load-index" data-video-id="' +
        attr(video.videoId) + '">重试</button></div>';
    } else if (!index) {
      var hasAnything = video.hasIndex || video.indexStatus || video.sidecars;
      var fallbackSubitems = (video.sidecars && (video.sidecars.keyframeCount ||
        (video.sidecars.transcriptFiles || []).length || video.sidecars.featuresFile ||
        video.sidecars.indexFile)) ? indexSubitemsHtml(video, null) : '';
      body = fallbackSubitems +
        '<div class="ws-idx-plan">' +
        (video.indexStatus === 'indexing'
          ? '<span class="ws-spinner ws-spinner-xs"></span>正在拆解视频：生成口播分段与关键帧…'
          : (hasAnything
            ? '素材已上传，拆解完成后这里会显示时间轴文本与关键帧。'
            : '上传后会自动拆解视频，生成口播分段与关键帧。')) +
        '</div>' +
        '<div class="ws-idx-actions"><button class="ws-btn ws-btn-sm" type="button" data-act="trigger-index" data-video-id="' +
        attr(video.videoId) + '">' + (video.indexStatus === 'index_failed' ? '重新拆解' : '立即拆解') + '</button></div>';
    } else {
      body = indexSubitemsHtml(video, index) + timelineIndexHtml(index) +
        (Array.isArray(index.warnings) && index.warnings.length
          ? '<div class="ws-idx-warn">' + icon('alert', 13) +
            esc(index.warnings.slice(0, 2).join('；')) + '</div>' : '');
    }
    return '<div class="ws-idx-panel" data-path="' + attr(video.path) + '">' + body + '</div>';
  }
  function loadVideoIndex(videoId, options) {
    options = options || {};
    var id = String(videoId || '');
    if (!id) return Promise.resolve(null);
    if (state.indexCache[id] && !options.force) {
      return Promise.resolve(state.indexCache[id].index || state.indexCache[id]);
    }
    state.indexLoading[id] = true;
    state.indexErrors[id] = null;
    renderAll('videos');
    return api.videoIndex(id).then(function (data) {
      state.indexLoading[id] = false;
      state.indexApiAvailable = true;
      var index = (data && (data.index || data)) || null;
      var summary = normalizeIndexSummary((data && data.index_summary) || (index && index.summary) || {});
      state.indexCache[id] = { index: index, summary: summary, raw: data || {} };
      state.indexErrors[id] = null;
      var video = videoById(id);
      if (video) {
        video.indexStatus = 'indexed';
        video.hasIndex = true;
        if (summary && (summary.segments != null || summary.keyframes != null)) {
          video.indexSummary = summary;
        }
      }
      try {
        document.dispatchEvent(new CustomEvent('lf:workspace:index', {
          detail: { videoId: id, index: index, summary: summary }
        }));
      } catch (e) { /* noop */ }
      renderAll('videos');
      return index;
    }).catch(function (error) {
      state.indexLoading[id] = false;
      var missing = !!(error && (error.status === 404 || error.code === 'INDEX_NOT_FOUND' ||
        error.code === 'NOT_FOUND' || error.code === 'INDEX_MISSING'));
      if (missing) {
        // 索引尚未生成（后端返回 404）→ 展示素材子项 + 「立即拆解」，不算错误
        state.indexApiAvailable = true;
        state.indexErrors[id] = null;
        state.indexCache[id] = { index: null, missing: true, summary: null };
        renderAll('videos');
        return null;
      }
      state.indexErrors[id] = error;
      renderAll('videos');
      if (!options.silent) {
        uiToast('warn', '素材索引读取失败', (error && error.message) || '稍后重试');
      }
      return null;
    });
  }
  function triggerVideoIndex(videoId, force) {
    var id = String(videoId || '');
    if (!id) return Promise.resolve(null);
    if (state.indexApiAvailable === false && !force) return Promise.resolve(null);
    var video = videoById(id);
    if (video) { video.indexStatus = 'indexing'; video.indexStatusLabel = '拆解中'; }
    renderAll('videos');
    return api.triggerVideoIndex(id, { force: !!force }).then(function (data) {
      state.indexApiAvailable = true;
      var index = (data && (data.index || data)) || null;
      var summary = normalizeIndexSummary((data && data.index_summary) || (index && index.summary) || {});
      if (index && (Array.isArray(index.timeline) || index.summary)) {
        state.indexCache[id] = { index: index, summary: summary, raw: data || {} };
        if (video) {
          video.indexStatus = 'indexed';
          video.indexStatusLabel = '索引完成';
          video.hasIndex = true;
          video.indexSummary = summary;
        }
      } else if (video) {
        video.indexStatus = (data && data.status) || 'indexing';
      }
      state.indexExpanded[id] = true;
      renderAll('videos');
      loadVideos(state.projectId, { silent: true });
      if (video && video.indexStatus === 'indexed') {
        loadVideoIndex(id, { silent: true });
      } else {
        scheduleIndexPoll(id);
      }
      return data;
    }).catch(function (error) {
      var missingRoute = !!(error && error.status === 404 && error.code !== 'INDEX_FAILED');
      if (missingRoute) {
        // 后端索引接口尚未就绪（或该视频无索引）：静默降级为「素材已就绪」，不误报失败
        state.indexApiAvailable = false;
        if (video) { video.indexStatus = ''; }
        renderAll('videos');
        return null;
      }
      // 超时/网络中断不等于拆解失败：后端可能仍在生成，转为「拆解中」并轮询
      var softError = !error || !error.status || error.status === 0 ||
        error.code === 'TIMEOUT' || error.code === 'REQUEST_TIMEOUT' ||
        error.code === 'NETWORK_ERROR' || error.code === 'NETWORK';
      if (softError) {
        if (video) { video.indexStatus = 'indexing'; }
        renderAll('videos');
        uiToast('info', '视频拆解中', '拆解时间稍长，后台仍在生成，完成后会自动刷新');
        scheduleIndexPoll(id);
        return null;
      }
      if (video) { video.indexStatus = 'index_failed'; }
      renderAll('videos');
      uiToast('err', '素材拆解失败', (error && error.message) || '请稍后重试');
      return null;
    });
  }
  function toggleVideoIndex(videoId) {
    var id = String(videoId || '');
    var video = videoById(id);
    if (!video) return;
    if (state.indexExpanded[id]) {
      state.indexExpanded[id] = false;
      renderAll('videos');
      return;
    }
    state.indexExpanded[id] = true;
    renderAll('videos');
    if (!state.indexCache[id]) loadVideoIndex(id);
    setTimeout(function () {
      var row = findVideoRowEl(video.path);
      if (row && row.scrollIntoView) {
        try { row.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } catch (e) { /* noop */ }
      }
    }, 80);
  }
  function openVideoIndex(videoId) {
    var id = String(videoId || '');
    if (!id) return;
    var video = videoById(id);
    var record = findMount('main');
    if (!isProviderMode() && record && video && !state.selectedPath && !state.result && !state.resultLoading) {
      state.indexExpanded[id] = true;
      renderAll('videos');
      if (!state.indexCache[id]) loadVideoIndex(id);
      return;
    }
    // 页面未挂载 / 非列表视图：弹层预览（供 frontend 调用）
    loadVideoIndex(id, { silent: true }).then(function (index) {
      var cached = state.indexCache[id];
      var indexData = index || (cached && cached.index) || null;
      var body = indexData ? timelineIndexHtml(indexData) : '<div class="ws-idx-plan">暂无素材索引，可在「我的视频」中重新拆解。</div>';
      uiModal({
        title: (video && video.name) || '素材索引',
        width: 820,
        body: '<div class="ws-idx-panel ws-idx-panel-modal">' +
          (video ? indexSubitemsHtml(video, indexData || {}) : '') + body + '</div>',
        footer: '<button class="ws-btn" type="button" data-close="1">关闭</button>'
      });
    });
  }
  function scheduleIndexPoll(videoId) {
    var id = String(videoId || '');
    if (!id || state.indexPollTimers[id]) return;
    var attempts = 0;
    function tick() {
      delete state.indexPollTimers[id];
      if (attempts++ >= 40) return;
      loadVideos(state.projectId, { silent: true }).then(function () {
        var video = videoById(id);
        if (!video) return;
        if (video.indexStatus === 'indexing' || video.indexStatus === 'uploaded') {
          state.indexPollTimers[id] = setTimeout(tick, 3000);
          return;
        }
        if (video.indexStatus === 'indexed' && state.indexExpanded[id]) {
          loadVideoIndex(id, { silent: true });
        }
      }).catch(function () { /* noop */ });
    }
    state.indexPollTimers[id] = setTimeout(tick, 3000);
  }
  function ensureIndexesAfterUpload() {
    if (!state.projectId || isProviderMode()) return;
    if (state.indexApiAvailable === false) return;
    var pid = state.projectId;
    var rels = (state.upload.uploadedPaths || []).slice();
    if (!rels.length) return;
    // 文件夹批量上传含 txt/srt/keyframes/features 时，用 force 重建一次以吸收 sidecar（同等内容幂等）
    var hasSidecars = rels.some(function (rel) { return !isVideo(rel); });
    setTimeout(function () {
      if (pid !== state.projectId) return;
      loadVideos(pid, { silent: true }).then(function (rows) {
        var candidates = (rows || []).filter(function (video) {
          if (!isVideo(video.name)) return false;
          var matched = rels.some(function (rel) {
            var base = String(rel || '').split('/').pop();
            return video.path === rel || video.path.indexOf(rel) >= 0 ||
              (base && video.path.split('/').pop() === base);
          });
          if (!matched) return false;
          if (hasSidecars) return true;
          return video.indexStatus !== 'indexed' && video.indexStatus !== 'indexing';
        }).slice(0, 12);
        candidates.forEach(function (video) { triggerVideoIndex(video.videoId, hasSidecars); });
      }).catch(function () { /* noop */ });
    }, 900);
  }

  var _treeSidecarCache = { tree: null, map: null };
  function treeSidecarMap(tree) {
    if (!tree || !tree.root) return {};
    if (_treeSidecarCache.tree === tree && _treeSidecarCache.map) return _treeSidecarCache.map;
    var dirs = {};
    var videoPaths = [];
    (function walk(node) {
      var key = node.path || '';
      dirs[key] = dirs[key] || [];
      (node.children || []).forEach(function (child) {
        dirs[key].push(child);
        if (child.type === 'dir') { walk(child); return; }
        if (isVideo(child.name)) videoPaths.push(child.path);
      });
    })(tree.root);
    function countImages(node) {
      var count = 0;
      (node.children || []).forEach(function (child) {
        if (child.type === 'dir') count += countImages(child);
        else if (isImage(child.name)) count += 1;
      });
      return count;
    }
    var map = {};
    videoPaths.forEach(function (path) {
      var dirPath = path.indexOf('/') >= 0 ? path.slice(0, path.lastIndexOf('/')) : '';
      var siblings = dirs[dirPath] || [];
      var sidecars = { transcriptFiles: [], keyframeCount: 0, featuresFile: null, indexFile: null, indexFileName: '' };
      siblings.forEach(function (sib) {
        if (sib.type === 'dir') {
          if (/keyframe|frames|关键帧/i.test(String(sib.name || ''))) sidecars.keyframeCount += countImages(sib);
          return;
        }
        var lower = String(sib.name || '').toLowerCase();
        if (/\.(txt|srt)$/.test(lower)) sidecars.transcriptFiles.push(sib.name);
        else if (lower === 'features.json') sidecars.featuresFile = sib.name;
        else if (/material_index/.test(lower)) { sidecars.indexFile = true; sidecars.indexFileName = sib.name; }
        else if (isImage(sib.name)) sidecars.keyframeCount += 1;
      });
      map[path] = sidecars;
    });
    _treeSidecarCache = { tree: tree, map: map };
    return map;
  }
  function enrichVideosWithTreeSidecars(rows) {
    if (!state.tree || !rows || !rows.length) return;
    var map = treeSidecarMap(state.tree);
    rows.forEach(function (video) {
      if (!video.sidecars && map[video.path]) video.sidecars = map[video.path];
    });
  }

  var _autoIndexTriggered = {};
  function maybeAutoIndexVideos(videos) {
    if (isProviderMode() || state.indexApiAvailable === false) return;
    var pid = state.projectId;
    var queue = (videos || []).filter(function (video) {
      return isVideo(video.name) && video.indexStatus === 'uploaded' &&
        !_autoIndexTriggered[video.videoId];
    }).slice(0, 6);
    if (!queue.length) return;
    queue.forEach(function (video) { _autoIndexTriggered[video.videoId] = true; });
    setTimeout(function () {
      if (pid !== state.projectId) return;
      queue.forEach(function (video) { triggerVideoIndex(video.videoId, false); });
    }, 400);
  }

  function loadVideos(projectId, options) {
    options = options || {};
    var pid = projectId || state.projectId;
    if (!pid) return Promise.resolve([]);
    state.videosLoading = true;
    state.videosError = null;
    if (!options.silent) renderAll('videos');
    return api.videos(pid).then(function (data) {
      if (pid !== state.projectId) return state.videos;
      var rows = normalizeVideoList(data, pid);
      enrichVideosWithTreeSidecars(rows);
      rows = filterDisplayVideos(rows).filter(function (video) { return !isVideoDeleted(video); });
      state.videos = rows;
      state.videosProjectId = pid;
      state.videosSource = 'api';
      state.videosStats = (data && data.stats) || null;
      state.videosError = null;
      rebuildVideoIndex();
      state.videosLoading = false;
      renderAll('videos');
      maybeAutoIndexVideos(rows);
      // 后端上传即索引（X-Auto-Analyze:1）时，行状态为「拆解中」→ 自动轮询直到完成
      rows.forEach(function (video) {
        if (video.indexStatus === 'indexing') scheduleIndexPoll(video.videoId);
      });
      return rows;
    }).catch(function (error) {
      if (pid !== state.projectId) return state.videos;
      var rows = filterDisplayVideos(videosFromTree(pid)).filter(function (video) { return !isVideoDeleted(video); });
      state.videos = rows;
      state.videosProjectId = pid;
      state.videosSource = rows.length ? 'tree' : 'none';
      state.videosStats = null;
      state.videosError = rows.length ? null : error;
      rebuildVideoIndex();
      state.videosLoading = false;
      renderAll('videos');
      return rows;
    });
  }
  function videosFromTree(projectId) {
    return videosFromTreeData(state.tree, projectId || state.projectId);
  }
  function skeletonVideoListHtml() {
    var html = '';
    for (var i = 0; i < 4; i++) {
      html += '<div class="ws-vrow ws-vrow-skeleton"><span class="ws-vthumb skeleton"></span>' +
        '<div class="ws-vmain"><span class="skeleton" style="width:38%;height:16px"></span>' +
        '<span class="skeleton" style="width:26%;height:12px;margin-top:8px"></span></div>' +
        '<span class="skeleton" style="width:96px;height:34px"></span></div>';
    }
    return html;
  }
  function libStatHtml(label, value, tone) {
    return '<div class="ws-lib-stat' + (tone ? ' tone-' + tone : '') + '">' +
      '<b>' + num(value, 0) + '</b><span>' + esc(label) + '</span></div>';
  }
  function emptyLibraryHtml() {
    return '<div class="ws-lib-empty">' +
      '<div class="ws-lib-empty-ico">' + icon('video', 30) + '</div>' +
      '<h3>还没有视频</h3>' +
      '<p>导入拍好的视频，或直接导入拆解好的素材包（视频 + 文案 + 关键帧），自动完成拆解并告诉你哪里能改。</p>' +
      '<div class="ws-lib-empty-actions">' +
      '<button class="ws-btn primary" type="button" data-act="lib-upload-video">' + icon('upload', 15) + '导入视频</button>' +
      '<button class="ws-btn" type="button" data-act="lib-upload-zip">' + icon('folderUp', 15) + '导入素材包（.zip）</button>' +
      '<button class="ws-btn" type="button" data-act="lib-upload-folder">' + icon('folderOpen', 15) + '导入文件夹</button>' +
      '</div>' +
      '<a class="ws-link" href="#/survey">不知道怎么拍？去填量表</a>' +
      '</div>';
  }
  function videoLibraryHtml() {
    var rows = state.videos || [];
    var counts = videoStats();
    // 空项目：只保留 1 个上传 CTA + 「去填量表」次入口（不再重复顶部上传区）
    if (!rows.length && !state.videosLoading) {
      return '<div class="ws-lib">' + emptyLibraryHtml() + '</div>';
    }
    var html = '<div class="ws-lib">';
    html += '<div class="ws-lib-top">' +
      '<div class="ws-upzone" data-act="lib-pick" role="button" tabindex="0" aria-label="上传视频或文件夹">' +
      '<span class="ws-upzone-ico">' + icon('upload', 22) + '</span>' +
      '<div class="ws-upzone-text"><b>拖入视频或文件夹</b>' +
      '<span>支持 mp4 · 可批量 · 一次拖入整个文件夹</span></div>' +
      '<div class="ws-upzone-actions">' +
      '<button class="ws-btn primary" type="button" data-act="lib-upload-video">' + icon('upload', 15) + '导入视频</button>' +
      '<button class="ws-btn" type="button" data-act="lib-upload-zip">' + icon('folderUp', 15) + '导入素材包（.zip）</button>' +
      '<button class="ws-btn" type="button" data-act="lib-upload-folder">' + icon('folderOpen', 15) + '导入文件夹</button>' +
      '</div></div>' +
      '<div class="ws-lib-stats">' +
      libStatHtml('视频数', counts.total) +
      libStatHtml('已诊断', counts.diagnosed, 'ok') +
      libStatHtml('待诊断', counts.pending, counts.pending ? 'warn' : '') +
      '</div></div>';
    if (state.videosLoading && !rows.length) {
      html += '<div class="ws-vlist">' + skeletonVideoListHtml() + '</div>';
    } else if (rows.length) {
      var pendingScripts = (state.scriptVideos || []).filter(function (row) { return row.shoot_status !== 'shot'; });
      if (pendingScripts.length) html += pendingScriptsStripHtml(pendingScripts);
      html += '<div class="ws-vlist">' + rows.map(function (video) {
        var expanded = !!state.indexExpanded[video.videoId];
        return '<div class="ws-vitem' + (expanded ? ' is-expanded' : '') + '">' +
          videoRowHtml(video) + (expanded ? videoIndexPanelHtml(video) : '') + '</div>';
      }).join('') + '</div>';
      if (state.videosSource !== 'api') {
        html += '<div class="ws-lib-footnote" data-provider-only="1">' +
          '列表由本地文件树生成（诊断列表接口暂不可用）</div>';
      }
    }
    html += '</div>';
    return html;
  }
  function pendingScriptsStripHtml(rows) {
    var html = '<div class="ws-shoot-strip"><span class="ws-shoot-label">' +
      icon('script', 15) + '待拍脚本</span>';
    rows.slice(0, 3).forEach(function (row) {
      html += '<span class="ws-shoot-item" title="' + attr(row.title || row.name) + '">' +
        esc(row.title || row.name) + '</span>';
    });
    if (rows.length > 3) html += '<span class="ws-shoot-more">+' + (rows.length - 3) + '</span>';
    html += '<button class="ws-btn ws-btn-quiet" type="button" data-act="open-scripts">查看脚本</button></div>';
    return html;
  }
  function videoStatusChip(video) {
    var status = video.status || 'undiagnosed';
    var label = status === 'new_version' ? '有新版本待对比' : (VIDEO_STATUS[status] || '未诊断');
    return '<span class="ws-vstatus is-' + attr(status) + '">' + esc(label) + '</span>';
  }
  function videoRowHtml(video) {
    var textRow = video.kind === 'text' && !isVideo(video.name);
    var diagnosedText = video.diagnosedAt ? ('诊断于 ' + timeLabel(video.diagnosedAt))
      : (video.status === 'diagnosing' ? '正在诊断…' : '尚未诊断');
    var actionLabel = textRow ? '开始诊断'
      : (video.hasNewVersion ? '看新版诊断'
        : (video.status === 'diagnosed' ? '查看诊断' : '开始诊断'));
    var poster = video.posterUrl
      ? '<img loading="lazy" src="' + attr(video.posterUrl) + '" alt="">'
      : '<span class="ws-vthumb-ph">' + icon(textRow ? 'text' : 'play', 20) + '</span>';
    var thumbHtml = textRow
      ? '<span class="ws-vthumb ws-vthumb-text" title="纯文案素材" aria-hidden="true">' + poster + '</span>'
      : '<button class="ws-vthumb" type="button" data-act="play-video" data-path="' +
        attr(video.path) + '" aria-label="播放 ' + attr(video.name) + '">' + poster +
        (video.durationLabel ? '<span class="ws-vdur">' + esc(video.durationLabel) + '</span>' : '') +
        '</button>';
    return '<div class="ws-vrow' + (textRow ? ' ws-vrow-text' : '') + '" data-path="' + attr(video.path) + '" data-video-id="' +
      attr(video.videoId) + '" data-status="' + attr(video.status) + '">' +
      thumbHtml +
      '<div class="ws-vmain">' +
      '<div class="ws-vtitle"><b>' + esc(video.name) + '</b>' + videoStatusChip(video) +
      (video.kind === 'text' ? '<span class="ws-vkind">文案</span>' : '') + '</div>' +
      '<div class="ws-vmeta"><span>' + esc(diagnosedText) + '</span>' +
      (video.durationLabel ? '<span>' + esc(video.durationLabel) + '</span>' : '') +
      (video.size ? '<span>' + esc(fmtBytes(video.size)) + '</span>' : '') +
      (video.score != null && video.status !== 'undiagnosed'
        ? '<span class="ws-vscore">' + esc((video.metric || '得分') + ' ') + num(video.score) + '</span>' : '') +
      '</div>' +
      ((video.kind === 'video' || isVideo(video.name)) ? videoIndexLineHtml(video) : '') +
      (video.hasNewVersion
        ? '<div class="ws-vnew">这条视频有新版本内容，可对比上次诊断看改进了什么</div>' : '') +
      '</div>' +
      '<div class="ws-vactions">' +
      '<button class="ws-btn primary" type="button" data-act="diagnose" data-video-id="' +
      attr(video.videoId) + '" data-path="' + attr(video.path) + '">' + esc(actionLabel) + '</button>' +
      (textRow ? '' : '<button class="ws-btn ws-btn-quiet" type="button" data-act="play-video" data-path="' +
        attr(video.path) + '">' + icon('play', 14) + '播放</button>') +
      '<button class="ws-icon-btn" type="button" data-act="video-more" data-path="' +
      attr(video.path) + '" data-video-id="' + attr(video.videoId) + '" aria-label="更多操作">' +
      icon('more') + '</button>' +
      '</div></div>';
  }
  /* 首帧/时长补全：后端没有 poster/duration 时，前端用 <video preload=metadata> 懒加载首帧+时长。
     只在客户版视频库可见时触发，最多同时处理 12 条，失败静默降级（保持占位图标）。 */
  var _mediaHydration = { done: {}, running: false };
  function findVideoRowEl(path) {
    var record = findMount('main');
    if (!record) return null;
    var rows = qa(record.root, '.ws-vrow');
    for (var i = 0; i < rows.length; i++) {
      if (rows[i].getAttribute('data-path') === path) return rows[i];
    }
    return null;
  }
  function updateVideoRowDom(video) {
    var row = findVideoRowEl(video.path);
    if (!row) return;
    var thumb = q(row, '.ws-vthumb');
    if (thumb && video.posterUrl) {
      var ph = q(thumb, '.ws-vthumb-ph');
      if (ph) {
        thumb.innerHTML = '<img loading="lazy" src="' + attr(video.posterUrl) + '" alt="">' +
          (video.durationLabel ? '<span class="ws-vdur">' + esc(video.durationLabel) + '</span>' : '');
      }
    }
    var durEl = q(row, '.ws-vdur');
    if (!durEl && video.durationLabel && thumb) {
      var span = document.createElement('span');
      span.className = 'ws-vdur';
      span.textContent = video.durationLabel;
      thumb.appendChild(span);
    } else if (durEl && video.durationLabel) {
      durEl.textContent = video.durationLabel;
    }
    var meta = q(row, '.ws-vmeta');
    if (meta && video.durationLabel && meta.textContent.indexOf(':') < 0) {
      var node = document.createElement('span');
      node.textContent = video.durationLabel;
      meta.insertBefore(node, meta.children[1] || null);
    }
  }
  function hydrateOneVideo(video) {
    var finished = false;
    var element = null;
    function finish() {
      if (finished) return;
      finished = true;
      if (element) {
        try { element.removeAttribute('src'); element.load(); } catch (e) { /* noop */ }
      }
    }
    try {
      element = document.createElement('video');
      element.preload = 'metadata';
      element.muted = true;
      element.playsInline = true;
      element.setAttribute('playsinline', '');
      element.crossOrigin = 'anonymous';
      element.style.cssText = 'position:absolute;width:1px;height:1px;opacity:0;pointer-events:none;left:-9999px';
      document.body.appendChild(element);
      var captured = false;
      var frameAttempts = 0;
      function frameBrightness(ctx) {
        try {
          var data = ctx.getImageData(0, 0, 32, 18).data;
          var sum = 0, count = 0;
          for (var i = 0; i < data.length; i += 4) {
            sum += (data[i] + data[i + 1] + data[i + 2]) / 3;
            count += 1;
          }
          return count ? sum / count : 255;
        } catch (e) { return 255; }
      }
      function captureFrame() {
        if (captured || !element) return;
        captured = true;
        var data = '';
        var brightness = 255;
        try {
          var canvas = document.createElement('canvas');
          // 9:16 竖屏缩略图（与后端 poster 480×854 比例一致，cover 裁切不拉伸）
          canvas.width = 108;
          canvas.height = 192;
          var ctx = canvas.getContext('2d');
          if (ctx) {
            var sourceWidth = element.videoWidth || 9;
            var sourceHeight = element.videoHeight || 16;
            var scale = Math.max(canvas.width / sourceWidth, canvas.height / sourceHeight);
            var drawWidth = sourceWidth * scale;
            var drawHeight = sourceHeight * scale;
            ctx.drawImage(element, (canvas.width - drawWidth) / 2, (canvas.height - drawHeight) / 2,
              drawWidth, drawHeight);
            brightness = frameBrightness(ctx);
            if (brightness >= 14) data = canvas.toDataURL('image/jpeg', 0.72);
          }
        } catch (e) { /* tainted/不支持时忽略 */ }
        // 首帧过黑（片头黑场）→ 换一个时间点再取一次
        if (!data && frameAttempts < 2 && isFinite(element.duration) && element.duration > 0) {
          frameAttempts += 1;
          captured = false;
          var retrySeek = frameAttempts === 1
            ? Math.min(3.0, Math.max(1.0, element.duration * 0.18))
            : Math.min(element.duration - 0.1, Math.max(1.0, element.duration * 0.5));
          try { element.currentTime = retrySeek; return; } catch (e) { /* 走兜底 */ }
        }
        if (data) video.posterUrl = data;
        updateVideoRowDom(video);
        try { element.remove(); } catch (e) { /* noop */ }
        finish();
      }
      element.addEventListener('loadedmetadata', function () {
        if (isFinite(element.duration) && element.duration > 0) {
          video.duration = element.duration;
          video.durationLabel = fmtDuration(element.duration);
          updateVideoRowDom(video);
        }
        var seekTo = Math.min(2.0, Math.max(0.5, (element.duration || 1) * 0.1));
        try { element.currentTime = seekTo; } catch (e) { /* noop */ }
      });
      element.addEventListener('loadeddata', function () {
        if (element && element.currentTime > 0.05) captureFrame();
      });
      element.addEventListener('seeked', captureFrame);
      element.addEventListener('error', function () {
        try { element.remove(); } catch (e) { /* noop */ }
        finish();
      });
      element.src = video.videoUrl;
      setTimeout(function () {
        if (!finished) {
          try { element.remove(); } catch (e) { /* noop */ }
          finish();
        }
      }, 15000);
    } catch (error) {
      try { element && element.remove(); } catch (e) { /* noop */ }
      finish();
    }
  }
  function hydrateVideoMedia() {
    if (isProviderMode()) return;
    if (state.videosLoading) return;
    var rows = state.videos || [];
    var queue = [];
    for (var i = 0; i < rows.length && queue.length < 12; i++) {
      var video = rows[i];
      if (!video.videoUrl) continue;
      if (video.posterUrl && video.durationLabel) continue;
      if (_mediaHydration.done[video.videoId]) continue;
      _mediaHydration.done[video.videoId] = true;
      queue.push(video);
    }
    queue.forEach(hydrateOneVideo);
  }

  function loadVideosForCurrent() {
    if (state.projectId) loadVideos(state.projectId);
  }
  function openVideoPage(videoId) {
    var id = String(videoId || '');
    if (!id) { uiToast('warn', '视频信息缺失', '刷新后再试'); return; }
    var hash = '#/video?video=' + encodeURIComponent(id);
    try {
      if (window.LF && typeof LF.navigate === 'function') { LF.navigate(hash); return; }
    } catch (e) { /* fallback */ }
    location.hash = hash;
  }
  function deleteVideo(videoId, options) {
    options = options || {};
    var id = String(videoId || '');
    var video = videoById(id);
    var path = (video && video.path) || options.path || '';
    if (!id && !path) return Promise.resolve(false);
    var name = (video && video.name) || Path_basename(path) || '这个视频';
    return confirmDialog({
      title: '删除视频',
      message: '确定删除「' + name + '」？',
      hint: '删除后会一并移除它的素材索引和诊断记录，原文件也会删除，无法恢复。',
      okText: '删除',
      danger: true
    }).then(function (confirmed) {
      if (!confirmed) return false;
      return api.deleteVideo(id).catch(function (error) {
        // 后端 DELETE 接口未就绪时兜底走项目节点删除
        var unsupported = error && (error.status === 404 || error.status === 405 ||
          error.code === 'NOT_FOUND' || error.code === 'METHOD_NOT_ALLOWED');
        if (unsupported && path && state.projectId) {
          return api.deleteNode(state.projectId, [path]);
        }
        throw error;
      }).then(function () {
        delete state.indexCache[id];
        delete state.indexExpanded[id];
        delete state.indexLoading[id];
        delete state.indexErrors[id];
        state.videos = (state.videos || []).filter(function (row) {
          return row.videoId !== id && (!path || row.path !== path);
        });
        state.deletedVideoIds[id] = Date.now();
        if (path) state.deletedVideoPaths[path] = Date.now();
        if (name) state.deletedVideoNames[name] = Date.now();
        rebuildVideoIndex();
        if (state.selectedPath === path) {
          state.selectedPath = null;
          state.result = null;
          state.resultPath = null;
        }
        renderAll('videos');
        if (state.projectId) {
          loadVideos(state.projectId, { force: true, silent: true });
          refreshProjectStats();
        }
        // 后端列表可能滞后/重建出新 video_id：tombstone 持续到列表不再出现该 id 或 path
        function reconcileDeleted() {
          var attempts = 0;
          function tick() {
            attempts += 1;
            if (!state.projectId || attempts > 40) return;
            api.videos(state.projectId).then(function (data) {
              var rows = normalizeVideoList(data, state.projectId);
              var present = rows.some(function (row) {
                return row.videoId === id || (path && row.path === path) ||
                  (name && row.name === name);
              });
              if (!present) {
                delete state.deletedVideoIds[id];
                if (path) delete state.deletedVideoPaths[path];
                if (name) delete state.deletedVideoNames[name];
                return;
              }
              setTimeout(tick, 3000);
            }).catch(function () {
              if (attempts < 40) setTimeout(tick, 3000);
            });
          }
          setTimeout(tick, 1500);
        }
        reconcileDeleted();
        try {
          document.dispatchEvent(new CustomEvent('lf:workspace:video-deleted', {
            detail: { videoId: id, path: path }
          }));
        } catch (e) { /* noop */ }
        uiToast('ok', '视频已删除', '列表、索引与诊断状态已同步');
        return true;
      }).catch(function (error) {
        uiToast('err', '删除失败', (error && error.message) || '请稍后重试');
        return false;
      });
    });
  }
  function openVideoDiagnosis(videoId) {
    var id = videoId ? String(videoId) : '';
    if (!id) {
      var first = (state.videos || [])[0];
      if (first) id = first.videoId;
    }
    if (!id) {
      uiToast('warn', '请先上传视频', '上传后即可对视频做诊断');
      return;
    }
    var hash = '#/diagnose?video=' + encodeURIComponent(id);
    try {
      if (window.LF && typeof LF.navigate === 'function') { LF.navigate(hash); return; }
    } catch (e) { /* fallback */ }
    location.hash = hash;
  }
  function openVideoPlayer(options) {
    options = options || {};
    var path = options.path || '';
    var projectId = options.projectId || state.projectId;
    if (!path || !projectId) { uiToast('warn', '无法播放', '视频文件不存在'); return; }
    var video = options.video || state.videoIndex[options.videoId] || null;
    var name = options.name || (video && video.name) || Path_basename(path);
    var url = options.url || (video && video.videoUrl) || api.assetUrl(projectId, path);
    var poster = options.poster || (video && video.posterUrl) || '';
    closeVideoPlayer();
    var body = '<div class="ws-player">' +
      '<div class="ws-player-loading" data-ref="plLoading">' +
      '<span class="ws-spinner"></span><span>正在加载视频…</span></div>' +
      '<video class="ws-player-video" data-ref="plVideo" controls playsinline preload="metadata" ' +
      (poster ? 'poster="' + attr(poster) + '" ' : '') +
      'src="' + attr(url) + '" aria-label="' + attr(name) + '"></video>' +
      '<div class="ws-player-error" data-ref="plError" hidden>' +
      '<b>视频加载失败</b><span>可能是文件已被删除，或服务暂时不可用。</span>' +
      '<div class="ws-player-error-actions">' +
      '<button class="ws-btn primary" type="button" data-ref="plRetry">重试</button>' +
      '<button class="ws-btn" type="button" data-ref="plDownload">下载原视频</button>' +
      '</div></div></div>';
    var playerState = { path: path, projectId: projectId, name: name, url: url, ready: false };
    state.player = playerState;
    try {
      var close = uiModal({
        title: name,
        width: 900,
        body: body,
        onMount: function (wrap, closeFn) {
          playerState.close = closeFn;
          var videoEl = q(wrap, '[data-ref="plVideo"]');
          var loadingEl = q(wrap, '[data-ref="plLoading"]');
          var errorEl = q(wrap, '[data-ref="plError"]');
          function setVisible(el, visible) {
            if (!el) return;
            el.hidden = !visible;
            // 部分元素显式 display:flex/block，需要 style 兜底才能真正隐藏
            el.style.display = visible ? '' : 'none';
          }
          function showError(message) {
            setVisible(loadingEl, false);
            setVisible(errorEl, true);
            setVisible(videoEl, false);
            playerState.error = message || '加载失败';
          }
          function onReady() {
            setVisible(loadingEl, false);
            setVisible(errorEl, false);
            setVisible(videoEl, true);
            playerState.ready = true;
            playerState.readyState = videoEl ? videoEl.readyState : 0;
            playerState.duration = videoEl ? videoEl.duration : null;
            try { videoEl.play().catch(function () { /* 自动播放被拦截时用户可点播放 */ }); } catch (e) { /* noop */ }
          }
          if (videoEl) {
            videoEl.addEventListener('loadedmetadata', onReady);
            videoEl.addEventListener('canplay', onReady);
            videoEl.addEventListener('error', function () {
              showError('视频加载失败');
            });
          }
          var retryEl = q(wrap, '[data-ref="plRetry"]');
          if (retryEl) {
            retryEl.addEventListener('click', function () {
              if (!videoEl) return;
              setVisible(errorEl, false);
              setVisible(videoEl, true);
              setVisible(loadingEl, true);
              var joiner = url.indexOf('?') >= 0 ? '&' : '?';
              videoEl.src = url + joiner + '_r=' + Date.now();
              try { videoEl.load(); } catch (e) { /* noop */ }
            });
          }
          var downloadEl = q(wrap, '[data-ref="plDownload"]');
          if (downloadEl) {
            downloadEl.addEventListener('click', function () {
              var joiner = url.indexOf('?') >= 0 ? '&' : '?';
              window.open(url + joiner + 'download=1', '_blank', 'noopener');
            });
          }
        }
      });
      playerState.close = close;
    } catch (error) {
      uiToast('err', '无法打开播放器', (error && error.message) || String(error));
    }
  }
  function closeVideoPlayer() {
    if (state.player && typeof state.player.close === 'function') {
      try { state.player.close(); } catch (e) { /* noop */ }
    }
    state.player = null;
  }
  function openVideoMoreMenu(anchorEl) {
    if (!anchorEl) return;
    var path = anchorEl.getAttribute('data-path') || '';
    var videoId = anchorEl.getAttribute('data-video-id') || '';
    var video = state.videoIndex[videoId] || null;
    var rect = anchorEl.getBoundingClientRect();
    openMenu(rect.right, rect.bottom + 4, [
      {
        label: '播放视频', icon: 'play',
        action: function () { openVideoPlayer({ path: path, videoId: videoId, video: video }); }
      },
      {
        label: '诊断这条视频', icon: 'analyze',
        action: function () { openVideoDiagnosis(videoId); }
      },
      {
        label: '下载原视频', icon: 'download',
        action: function () {
          var joiner = (video && video.videoUrl ? video.videoUrl : api.assetUrl(state.projectId, path));
          window.open(joiner + (joiner.indexOf('?') >= 0 ? '&' : '?') + 'download=1', '_blank', 'noopener');
        }
      },
      {
        label: '重命名', icon: 'edit',
        action: function () { openRenameNode(path); }
      },
      {
        label: '复制文件名', icon: 'file',
        action: function () {
          var name = (video && video.name) || Path_basename(path);
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(name).then(function () {
              uiToast('ok', '已复制', name);
            }).catch(function () { uiToast('info', '文件名', name); });
          } else {
            uiToast('info', '文件名', name);
          }
        }
      },
      { separator: true },
      {
        label: '删除视频', icon: 'trash', danger: true,
        action: function () { deleteVideo(videoId, { path: path }); }
      }
    ]);
  }
  function openVideosScripts() {
    if (!state.projectId) return;
    var pending = (state.scriptVideos || []).filter(function (row) { return row.shoot_status !== 'shot'; });
    if (pending.length) {
      selectFile(pending[0].path);
      return;
    }
    uiToast('info', '暂无待拍脚本', '可在「生成脚本」完成后保存到我的视频');
  }

  /* ======================================================================== */
  /* 项目 / 节点操作                                                           */
  /* ======================================================================== */
  function openNewProject() {
    promptDialog({
      title: '新建项目',
      label: '项目名称',
      placeholder: '例如：11 月直播引流视频复盘',
      okText: '创建项目',
      hint: isProviderMode()
        ? '一个项目 = 一个商家 / 一场直播 / 一批导流视频；数据保存在本机 userdata/projects。'
        : '给你的视频起个容易认的名字，例如「11 月气垫推广视频」。'
    }).then(function (name) {
      if (name == null) return;
      api.createProject({ name: name, note: '' }).then(function (project) {
        uiToast('ok', '项目已创建', project.name || project.id);
        state.projects.unshift(project);
        selectProject(project.id, { force: true, silent: true });
        loadProjects({ silent: true });
      }).catch(function (error) {
        uiToast('err', '创建项目失败', (error && error.message) || String(error));
      });
    });
  }
  function openRenameProject() {
    var project = currentProject();
    if (!project) return;
    promptDialog({
      title: '重命名项目',
      label: '项目名称',
      value: project.name || '',
      okText: '保存'
    }).then(function (name) {
      if (name == null) return;
      api.updateProject(project.id, { action: 'rename', name: name }).then(function (updated) {
        uiToast('ok', '项目已重命名', updated.name || '');
        state.project = updated;
        state.projects = state.projects.map(function (row) {
          return row.id === updated.id ? updated : row;
        });
        renderAll('project');
      }).catch(function (error) {
        uiToast('err', '重命名失败', (error && error.message) || String(error));
      });
    });
  }
  function confirmDeleteProject() {
    var project = currentProject();
    if (!project) return;
    confirmDialog({
      title: '删除项目',
      message: '确定删除项目「' + (project.name || project.id) + '」？',
      hint: '项目内全部文件与分析结果会被永久删除，无法恢复。',
      okText: '删除项目',
      danger: true
    }).then(function (confirmed) {
      if (!confirmed) return;
      api.deleteProject(project.id).then(function () {
        uiToast('ok', '项目已删除', project.name || project.id);
        state.projectId = null;
        state.project = null;
        state.tree = null;
        state.selectedPath = null;
        state.result = null;
        loadProjects();
      }).catch(function (error) {
        uiToast('err', '删除失败', (error && error.message) || String(error));
      });
    });
  }
  function openRenameNode(path) {
    if (!state.projectId) return;
    var node = state.tree ? findNode(state.tree.root, path) : null;
    if (!node) return;
    promptDialog({
      title: '重命名',
      label: '新名称',
      value: node.name || '',
      okText: '保存'
    }).then(function (name) {
      if (name == null) return;
      if (name === node.name) return;
      api.rename(state.projectId, path, name).then(function (result) {
        uiToast('ok', '已重命名', result.new_path || name);
        state.selectedPath = result.new_path || state.selectedPath;
        refreshTree();
        refreshProjectStats();
      }).catch(function (error) {
        uiToast('err', '重命名失败', (error && error.message) || String(error));
      });
    });
  }
  function confirmDeleteNodes(paths) {
    if (!state.projectId || !paths || !paths.length) return;
    confirmDialog({
      title: paths.length > 1 ? '删除文件' : '删除文件',
      message: '确定删除 ' + (paths.length > 1 ? paths.length + ' 个文件/目录' : '「' + paths[0] + '」') + '？',
      hint: '文件与分析结果会被永久删除，无法恢复。',
      okText: '删除',
      danger: true
    }).then(function (confirmed) {
      if (!confirmed) return;
      api.deleteNode(state.projectId, paths).then(function (result) {
        var count = (result && result.deleted && result.deleted.length) || 0;
        uiToast('ok', '已删除', count + ' 个文件/目录');
        if (state.selectedPath && paths.indexOf(state.selectedPath) >= 0) {
          state.selectedPath = null;
          state.result = null; state.resultPath = null;
        }
        refreshTree();
        refreshProjectStats();
      }).catch(function (error) {
        uiToast('err', '删除失败', (error && error.message) || String(error));
      });
    });
  }
  function showRowMenu(path, x, y) {
    var node = state.tree ? findNode(state.tree.root, path) : null;
    if (!node) return;
    var items = [];
    var analysis = node.analysis || {};
    if (node.type === 'dir') {
      var targets = descendantTargets(node);
      items.push({
        label: '分析该目录下文件', icon: 'analyze', hint: targets.length + ' 个目标',
        disabled: !targets.length,
        action: function () { startAnalyze(targets); }
      });
      items.push({
        label: '重命名目录', icon: 'edit',
        action: function () { openRenameNode(node.path); }
      });
      items.push({ separator: true });
      items.push({
        label: '删除目录', icon: 'trash', danger: true,
        action: function () { confirmDeleteNodes([node.path]); }
      });
      items.push({ label: '刷新文件树', icon: 'refresh', action: refreshTree });
    } else {
      var analyzable = node.kind === 'video' || (node.kind === 'text' && node.role !== 'transcript');
      if (analyzable) {
        items.push({
          label: analysis.status === 'failed' ? '重试分析' : (analysis.status === 'done' ? '重新分析' : '分析视频'),
          icon: 'analyze',
          action: function () { startAnalyze([node.path]); }
        });
      }
      if (analysis.status === 'done') {
        items.push({
          label: '查看分析结果', icon: 'play',
          action: function () { openResult(node.path); }
        });
      }
      items.push({
        label: '重命名', icon: 'edit',
        action: function () { openRenameNode(node.path); }
      });
      items.push({
        label: '复制相对路径', icon: 'file',
        action: function () {
          var text = node.path;
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(text).then(function () {
              uiToast('ok', '已复制', text);
            }).catch(function () { uiToast('info', '路径', text); });
          } else {
            uiToast('info', '路径', text);
          }
        }
      });
      items.push({ separator: true });
      items.push({
        label: '删除', icon: 'trash', danger: true,
        action: function () { confirmDeleteNodes([node.path]); }
      });
    }
    openMenu(x, y, items);
  }

  /* ======================================================================== */
  /* 文件选择 / 结果打开                                                       */
  /* ======================================================================== */
  function selectFile(path) {
    state.selectedPath = path;
    state.result = null;
    state.resultPath = null;
    state.resultHandled = false;
    renderAll('file');
    var record = findMount('main');
    if (record) {
      var root = record.root;
      var main = q(root, '[data-ref="mainBody"]');
      if (main) main.scrollTop = 0;
    }
  }
  function openResult(path, options) {
    options = options || {};
    if (!state.projectId || !path) return;
    state.selectedPath = path;
    state.resultPath = path;
    state.result = null;
    state.resultLoading = true;
    state.resultError = null;
    state.resultHandled = false;
    renderAll('result');
    api.item(state.projectId, path).then(function (item) {
      if (state.resultPath !== path) return;
      state.resultLoading = false;
      var analysisDetail = (item.analysis && item.analysis.detail) || null;
      var detail = {
        projectId: state.projectId,
        path: path,
        item: item,
        analysis: analysisDetail,
        project: item.project || state.project || null
      };
      var handled = false;
      if (typeof ws.onOpenResult === 'function') {
        try { ws.onOpenResult(detail); handled = true; } catch (error) {
          if (window.console && console.warn) console.warn('[workspace] onOpenResult error', error);
        }
      }
      try {
        var event = new CustomEvent('lf:workspace:result', { detail: detail, bubbles: true, cancelable: true });
        var notPrevented = document.dispatchEvent(event);
        if (!notPrevented) handled = true;
      } catch (e) { /* 老浏览器无 CustomEvent：忽略 */ }
      state.result = detail;
      state.resultHandled = handled;
      renderAll('result');
    }).catch(function (error) {
      if (state.resultPath !== path) return;
      state.resultLoading = false;
      state.resultError = error;
      state.result = null;
      renderAll('result');
      uiToast('err', '打开分析结果失败', (error && error.message) || String(error));
    });
  }

  /* ======================================================================== */
  /* 批量分析 / 任务轮询                                                       */
  /* ======================================================================== */
  function startAnalyze(paths) {
    if (!state.projectId) { uiToast('warn', '请先选择项目', ''); return; }
    var body = paths && paths.length ? { paths: paths } : { all: true };
    var targetCount = paths && paths.length ? paths.length : (collectTargetsInTree().length || null);
    if (targetCount === 0) {
      uiToast('warn', '没有可分析的文件', '请先导入 mp4 视频或 txt/srt 文案');
      return;
    }
    api.analyze(state.projectId, body).then(function (data) {
      uiToast('info', '已开始' + copyText().jobTitle, '共 ' + (data.total || '?') + ' 个文件，进度将在下方显示');
      state.jobVisible = true;
      attachJob(data.job_id);
      refreshProjectStats();
    }).catch(function (error) {
      if (error && error.code === 'JOB_ALREADY_RUNNING') {
        var jobId = error.payload && error.payload.details && error.payload.details.job_id;
        uiToast('info', '已有分析任务在进行', '已切换到现有任务进度');
        state.jobVisible = true;
        if (jobId) attachJob(jobId);
        return;
      }
      uiToast('err', '发起分析失败', (error && error.message) || String(error));
    });
  }
  function loadProjectJobs(pid) {
    if (!pid) return;
    api.jobs(pid, 8).then(function (data) {
      if (pid !== state.projectId) return;
      var jobs = (data && data.jobs) || [];
      var active = jobs.filter(function (job) {
        return job.status === 'pending' || job.status === 'running';
      })[0];
      if (active) { attachJob(active.id, { silent: true }); return; }
      if (!state.job || state.job.status === 'done' || state.job.status === 'failed' ||
        state.job.status === 'partial' || state.job.status === 'cancelled') {
        if (jobs.length) {
          state.job = jobs[0];
          state.jobId = jobs[0].id;
          renderAll('job');
        }
      }
    }).catch(function () { /* 任务列表失败不阻断主流程 */ });
  }
  function attachJob(jobId, options) {
    options = options || {};
    state.jobId = jobId;
    state.jobError = null;
    state.jobVisible = true;
    stopPolling();
    if (!options.silent) uiToast('info', '分析任务已启动', '进度会在下方实时更新');
    pollJob();
  }
  function stopPolling() {
    if (state.pollTimer) { clearTimeout(state.pollTimer); state.pollTimer = null; }
  }
  function pollJob() {
    if (!state.jobId) return;
    var jobId = state.jobId;
    api.job(jobId).then(function (job) {
      if (state.jobId !== jobId) return;
      state.job = job;
      state.jobError = null;
      renderAll('job');
      if (job.status === 'pending' || job.status === 'running') {
        state.pollTimer = setTimeout(pollJob, CFG.pollMs);
        return;
      }
      state.pollTimer = null;
      var key = 'done:' + job.id;
      if (state.lastFinishedJob !== key) {
        state.lastFinishedJob = key;
        var type = job.status === 'done' ? 'ok' : job.status === 'cancelled' ? 'info' : 'warn';
        var title = job.status === 'done' ? copyText().jobTitle + '完成'
          : job.status === 'cancelled' ? copyText().jobTitle + '已取消' : copyText().jobTitle + '结束（部分/全部失败）';
        var message = '完成 ' + (job.done || 0) + ' / ' + (job.total || 0) +
          (job.failed ? '，失败 ' + job.failed : '') +
          (job.elapsed_ms ? '，耗时 ' + (job.elapsed_ms / 1000).toFixed(1) + 's' : '');
        uiToast(type, title, message);
        refreshTree();
        refreshProjectStats();
      }
    }).catch(function (error) {
      if (state.jobId !== jobId) return;
      state.jobError = error;
      renderAll('job');
      state.pollTimer = setTimeout(pollJob, Math.max(2500, CFG.pollMs * 2));
    });
  }
  function cancelJob() {
    if (!state.jobId) return;
    api.cancelJob(state.jobId).then(function () {
      uiToast('info', '已请求取消任务', '正在等待当前文件处理结束');
    }).catch(function (error) {
      uiToast('err', '取消失败', (error && error.message) || String(error));
    });
  }
  function retryJob() {
    if (!state.jobId) return;
    api.retryJob(state.jobId).then(function (data) {
      uiToast('info', '已创建重试任务', '重试 ' + ((data.retried && data.retried.length) || 0) + ' 个失败项');
      if (data.job_id) attachJob(data.job_id);
    }).catch(function (error) {
      uiToast('err', '重试失败', (error && error.message) || String(error));
    });
  }

  /* ======================================================================== */
  /* 公开 API / 挂载方式 / 页面注册                                            */
  /* ======================================================================== */
  function ensureMounted(container) {
    state.mounted = true;
    if (!container) return;
    mountPage(container, { params: {} });
  }
  ws.init = function (options) {
    options = options || {};
    syncMode();
    bindModeEvents();
    bindScriptEvents();
    var container = options.mount || (typeof options.mount === 'string'
      ? document.querySelector(options.mount) : null);
    if (!container) {
      container = document.querySelector('[data-workspace-root]');
    }
    if (!container) {
      var view = document.getElementById('view');
      if (view && (location.hash || '').indexOf('workspace') >= 0) container = view;
    }
    if (!container) return null;
    state.ctx = options.params || {};
    return mountPage(container, { params: state.ctx });
  };
  /** Round4：脚本工作台保存脚本 → 我的视频（公开 API，frontend 可直接调用）。 */
  ws.saveScriptVideo = function (input) { return saveScriptVideo(input); };
  ws.loadScriptVideos = function (projectId) { return loadScriptVideos(projectId || state.projectId); };
  ws.uploadShotForScript = function (options) { return uploadShotForScript(options || {}); };
  ws.refreshScriptVideos = function () { return loadScriptVideos(state.projectId); };
  /* Round6：视频库公开接口（首页最近视频 / 诊断页元信息 / 诊断跳转） */
  ws.listVideos = function (options) {
    options = options || {};
    var limit = Number(options.limit) || 0;
    var explicitProject = options.projectId || '';
    var projectId = explicitProject || state.projectId || '';
    function finish(rows) {
      rows = filterDisplayVideos(rows).filter(function (video) { return !isVideoDeleted(video); }).slice();
      if (limit > 0) rows = rows.slice(0, limit);
      return rows;
    }
    function loadProject(pid) {
      if (!pid) return Promise.resolve([]);
      return api.videos(pid).then(function (data) {
        var rows = normalizeVideoList(data, pid).filter(function (video) {
          return !isVideoDeleted(video);
        });
        if (pid === state.projectId) {
          state.videos = rows;
          state.videosProjectId = pid;
          state.videosSource = 'api';
          state.videosStats = (data && data.stats) || null;
          rebuildVideoIndex();
        }
        return finish(rows);
      }).catch(function () {
        if (state.videosProjectId === pid && (state.videos || []).length) return finish(state.videos);
        return api.tree(pid).then(function (tree) {
          var rows = videosFromTreeData(tree, pid).filter(function (video) {
            return !isVideoDeleted(video);
          });
          if (pid === state.projectId) {
            state.videos = rows;
            state.videosProjectId = pid;
            state.videosSource = 'tree';
            rebuildVideoIndex();
          }
          return finish(rows);
        }).catch(function () { return []; });
      });
    }
    function loadDefaultProject() {
      return api.listProjects().then(function (data) {
        var rows = (data && data.projects) || [];
        var preferred = null;
        for (var i = 0; i < rows.length; i++) {
          if (rows[i].is_default) { preferred = rows[i]; break; }
        }
        preferred = preferred || rows[0];
        return preferred ? preferred.id : null;
      }).then(loadProject).catch(function () { return finish(state.videos); });
    }
    if (projectId && state.videosProjectId === projectId && (state.videos || []).length && !options.force) {
      return Promise.resolve(finish(state.videos));
    }
    // 首页「最近视频」：不指定 projectId 时优先跨项目聚合 /api/videos（backend v3，含 project_name 分组）
    if (!explicitProject) {
      return api.videosAll(limit > 0 ? Math.max(limit * 3, 12) : 50).then(function (data) {
        var rows = normalizeVideoList(data, '');
        return finish(rows);
      }).catch(loadDefaultProject);
    }
    return loadProject(projectId).catch(function () { return finish(state.videos); });
  };
  ws.getVideo = function (videoId) {
    var id = String(videoId || '');
    if (!id) return null;
    if (state.videoIndex[id]) return state.videoIndex[id];
    for (var i = 0; i < (state.videos || []).length; i++) {
      if (state.videos[i].videoId === id) return state.videos[i];
    }
    return null;
  };
  /** R8：异步版 getVideo（供 frontend #/video 拆解页使用；始终返回 Promise） */
  ws.videoFromList = function (videoId) {
    var id = String(videoId || '');
    if (!id) return Promise.resolve(null);
    if (state.deletedVideoIds[id]) return Promise.resolve(null);
    var cached = ws.getVideo(id);
    if (cached && !isVideoDeleted(cached)) return Promise.resolve(cached);
    function findBy(rows) {
      for (var i = 0; i < (rows || []).length; i++) {
        if (rows[i].videoId === id) return isVideoDeleted(rows[i]) ? null : rows[i];
      }
      return null;
    }
    return api.videosAll(200).then(function (data) {
      var rows = normalizeVideoList(data, '');
      var found = findBy(rows);
      if (found) return found;
      if (state.projectId) {
        return api.videos(state.projectId).then(function (projectData) {
          return findBy(normalizeVideoList(projectData, state.projectId));
        });
      }
      return null;
    }).catch(function () {
      if (!state.projectId) return null;
      return api.videos(state.projectId).then(function (projectData) {
        return findBy(normalizeVideoList(projectData, state.projectId));
      }).catch(function () { return null; });
    });
  };
  ws.openVideoDiagnosis = openVideoDiagnosis;
  ws.openVideoPlayer = openVideoPlayer;
  ws.closeVideoPlayer = closeVideoPlayer;
  ws.refreshVideos = function () { return loadVideos(state.projectId, { force: true }); };
  /* Round7：素材索引公开接口（供 frontend 首页/诊断页复用） */
  ws.openVideoIndex = openVideoIndex;
  ws.toggleVideoIndex = toggleVideoIndex;
  ws.loadVideoIndex = loadVideoIndex;
  ws.triggerVideoIndex = triggerVideoIndex;
  /* Round8：拆解页跳转 / 删除视频（供 frontend #/video 页面复用） */
  ws.openVideoPage = openVideoPage;
  ws.deleteVideo = deleteVideo;
  ws.isIndexExpanded = function (videoId) { return !!state.indexExpanded[String(videoId || '')]; };
  ws.refreshIndexes = function () {
    if (!state.projectId) return Promise.resolve([]);
    return loadVideos(state.projectId, { force: true });
  };
  ws.libraryHtml = videoLibraryHtml;
  ws.isProviderMode = isProviderMode;
  ws.mode = detectMode;
  ws.mountTree = function (container) {
    if (typeof container === 'string') container = document.querySelector(container);
    if (!container) return null;
    state.mounted = true;
    var root = mountSidebar(container, { page: false });
    if (!state.projects.length && state.apiOnline === null) loadProjects();
    return root;
  };
  ws.mountPanel = function (container) {
    if (typeof container === 'string') container = document.querySelector(container);
    if (!container) return null;
    state.mounted = true;
    container.innerHTML = '<div class="ws-panel-only"><div class="ws-jobbar" data-ref="jobbar" hidden></div>' +
      '<div class="ws-progress" data-ref="progress" hidden></div></div>';
    var root = container;
    var record = registerMount('panel', root, function () {
      renderJobBar(root);
      renderUploadPanel(root);
    });
    record.root = root;
    record.update();
    if (state.projectId) loadProjectJobs(state.projectId);
    return root;
  };
  ws.mountDropZone = function (container, options) {
    if (typeof container === 'string') container = document.querySelector(container);
    if (!container) return null;
    options = options || {};
    bindDropZone(container, function () { return options.projectId || state.projectId; });
    return container;
  };
  ws.openProject = function (projectId) {
    if (!projectId) return;
    if (state.projects.some(function (row) { return row.id === projectId; })) {
      selectProject(projectId);
    } else {
      state.projectId = projectId;
      loadProjects();
    }
  };
  ws.openResult = function (options) {
    options = options || {};
    var pid = options.projectId || state.projectId;
    if (pid && pid !== state.projectId) {
      state.projectId = pid;
      selectProject(pid);
    }
    if (options.path) openResult(options.path);
  };
  ws.refresh = function () {
    loadProjects();
    if (state.projectId) {
      loadTree(state.projectId);
      loadScriptVideos(state.projectId);
    }
  };
  ws.createProject = openNewProject;
  ws.openNewProject = openNewProject;
  ws.closeResult = closeResult;
  ws.render = function (ctx) { return mountPage(ctx && ctx.el ? ctx.el : document.getElementById('view'), ctx); };

  var pageModule = {
    title: '我的视频',
    render: function (ctx) {
      ctx = ctx || {};
      var el = ctx.el || document.getElementById('view');
      if (!el) return;
      mountPage(el, ctx);
    }
  };
  ws.page = pageModule;
  LF.pages.workspace = pageModule;
  LF.pages['my-videos'] = pageModule;
  if (typeof LF.registerPage === 'function') {
    try { LF.registerPage('workspace', pageModule); } catch (e) { /* noop */ }
    try { LF.registerPage('my-videos', pageModule); } catch (e) { /* noop */ }
  }
  if (typeof window.registerPage === 'function') {
    try { window.registerPage('workspace', pageModule); } catch (e) { /* noop */ }
  }

  // 模式/主题/脚本事件尽早绑定（页面渲染前也生效）
  syncMode();
  bindModeEvents();
  bindScriptEvents();

  // 自动挂载：宿主页面若提供 [data-workspace-root]（非 #view 路由模式）则自动初始化
  function autoMount() {
    if (state.mounted) return;
    var holder = document.querySelector('[data-workspace-root]');
    if (holder) ws.init({ mount: holder });
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', autoMount);
  } else {
    setTimeout(autoMount, 0);
  }
})();
