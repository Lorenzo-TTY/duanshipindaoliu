/* =============================================================================
   LIVEFLOW Quant Studio · motion.js   v1.0
   -----------------------------------------------------------------------------
   零依赖动效工具库（classic script，无需构建，挂到 window.MOTION）。

   设计原则
   - 性能优先：requestAnimationFrame 驱动；只动 transform / opacity / clip-path；
     will-change 仅在动画进行时挂 .m-animating，结束即移除；无布局抖动。
   - 可访问性：默认尊重 prefers-reduced-motion（可直接跳到终态）；
     支持 MOTION.setReduced(true) 手动降级（截图/QA/低配），
     动画元素不改变可点击性（reveal 过程中 pointer-events 由 CSS 控制）。
   - 自动增强：页面由 #view.innerHTML 重建时，MutationObserver 在绘制前同步
     重新挂载（count-up / reveal / chart draw-in / stagger / tooltip / ink 等），
     业务无需逐页调用；也提供全部手动 API。

   公开 API（window.MOTION）
   - 环境：prefersReduced() / setReduced(bool) / version / ready
   - 动画：tween(opts) / animateNumber(el, from, to, opts) / countUp(root, opts)
           staggerIn(els, opts) / revealOnScroll(root, opts) / revealAll(root)
           animateSVGPath(el, opts) / drawSVG(svg, opts) / animateSVG
           chartAnimation(target, opts) / animateCharts(root, opts)
           pageTransition(container, renderFn, opts) / enterPage(container, opts)
           smoothScrollTo(target, opts) / scrollTo / scrollIntoView
           magneticHover(el, opts) / ripple(el, event, opts) / bindRipple(el)
           spotlight(el) / animateOut(el, opts) / waitForAnimation(el, ms)
   - 组件增强：tooltip.bind/attach/show/hide / inkBar(container, opts)
                dropzone(el, opts) / progress(el, value) / indeterminate(el, on)
                flash(el) / staggerRows(container, rows)
   - 自动：autoInit() / enhance(root) / observe(root) / destroy()
   - 性能：raf/caf/nextFrame/onFrame/debounce/throttle/time/perf
   - 缓动：MOTION.easing.{linear,easeOutCubic,easeOutQuart,easeInOutCubic,easeInCubic,easeOutBack,easeOutExpo}
   ========================================================================== */
(function () {
  'use strict';

  var M = window.MOTION;
  if (M && M.__loaded) return;
  M = window.MOTION = {};

  var VERSION = '1.0.0';
  var doc = document;
  var rootEl = doc.documentElement;
  var bodyEl = doc.body;

  /* =========================================================================
     0 · 基础工具
     ========================================================================= */
  var raf = window.requestAnimationFrame
    ? function (cb) { return window.requestAnimationFrame(cb); }
    : function (cb) { return setTimeout(function () { cb(now()); }, 16); };
  var caf = window.cancelAnimationFrame
    ? function (id) { window.cancelAnimationFrame(id); }
    : function (id) { clearTimeout(id); };
  function now() {
    return (window.performance && window.performance.now) ? window.performance.now() : Date.now();
  }
  function clamp(v, a, b) { return v < a ? a : (v > b ? b : v); }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function toArray(v) {
    if (!v) return [];
    if (v.nodeType === 1 || v.nodeType === 9) return [v];
    if (typeof v === 'string') return [];
    if (typeof v.length === 'number') return Array.prototype.slice.call(v);
    return [v];
  }
  function on(el, ev, fn, opt) {
    if (el && el.addEventListener) el.addEventListener(ev, fn, opt || false);
    return function () { if (el && el.removeEventListener) el.removeEventListener(ev, fn, opt || false); };
  }
  function addClass(el, c) { if (el && el.classList && c) el.classList.add(c); }
  function removeClass(el, c) { if (el && el.classList && c) el.classList.remove(c); }
  function hasClass(el, c) { return !!(el && el.classList && c && el.classList.contains(c)); }
  function animateClass(el, cls, ms) { // 仅用于短生命周期 will-change 提示
    addClass(el, cls);
    return new Promise(function (resolve) {
      setTimeout(function () { removeClass(el, cls); resolve(); }, ms || 0);
    });
  }
  function escapeHtml(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function sanitizeTip(html) {
    var s = escapeHtml(String(html == null ? '' : html));
    var tags = ['b', 'strong', 'em', 'i', 'code', 'br', 'span'];
    tags.forEach(function (t) {
      s = s.split('&lt;' + t + '&gt;').join('<' + t + '>');
      s = s.split('&lt;/' + t + '&gt;').join('</' + t + '>');
    });
    s = s.split('&lt;br/&gt;').join('<br>').split('&lt;br /&gt;').join('<br>');
    s = s.replace(/\n/g, '<br>');
    return s;
  }

  /* =========================================================================
     1 · reduced-motion
     ========================================================================= */
  var mql = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
  function prefersReduced() {
    return !!(mql && mql.matches) || hasClass(rootEl, 'm-force-reduce');
  }
  if (mql) {
    var onMql = function (e) {
      if (e.matches) forceAllVisible();
    };
    if (mql.addEventListener) mql.addEventListener('change', onMql);
    else if (mql.addListener) mql.addListener(onMql);
  }
  function setReduced(flag) {
    rootEl.classList.toggle('m-force-reduce', !!flag);
    if (flag) forceAllVisible();
    return prefersReduced();
  }

  /* =========================================================================
     2 · 缓动 & tween
     ========================================================================= */
  var E = {
    linear: function (t) { return t; },
    easeOutCubic: function (t) { return 1 - Math.pow(1 - t, 3); },
    easeOutQuart: function (t) { return 1 - Math.pow(1 - t, 4); },
    easeInCubic: function (t) { return t * t * t; },
    easeInOutCubic: function (t) { return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; },
    easeOutBack: function (t) { var c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); },
    easeOutExpo: function (t) { return t === 1 ? 1 : 1 - Math.pow(2, -10 * t); }
  };
  function resolveEase(e) {
    if (typeof e === 'function') return e;
    if (typeof e === 'string' && E[e]) return E[e];
    return E.easeOutCubic;
  }

  /**
   * tween({duration, delay, easing, onUpdate(p, eased), onComplete, respectReduced})
   * -> {cancel(), finished: Promise<{done:boolean}>}
   */
  function tween(opts) {
    opts = opts || {};
    var duration = opts.duration == null ? 240 : Math.max(0, Number(opts.duration) || 0);
    var delay = opts.delay == null ? 0 : Math.max(0, Number(opts.delay) || 0);
    var ease = resolveEase(opts.easing);
    var respect = opts.respectReduced !== false;
    var cancelled = false, rafId = 0, timerId = 0, settled = false, startTs = 0;
    var resolveFinished;
    var finished = new Promise(function (res) { resolveFinished = res; });
    var handle = {
      finished: finished,
      cancel: function () {
        if (settled) return;
        cancelled = true;
        clearTimeout(timerId);
        if (rafId) caf(rafId);
        settled = true;
        resolveFinished({ done: false });
      }
    };
    function update(p) {
      if (settled) return;
      var e = ease(clamp(p, 0, 1));
      try { if (opts.onUpdate) opts.onUpdate(clamp(p, 0, 1), e); } catch (err) { /* 业务回调异常不影响动画 */ }
    }
    function finish(ok) {
      if (settled) return;
      settled = true;
      clearTimeout(timerId);
      if (rafId) caf(rafId);
      if (ok && opts.onComplete) { try { opts.onComplete(); } catch (err) { } }
      resolveFinished({ done: ok });
    }
    if (respect && prefersReduced()) {
      update(1);
      finish(true);
      return handle;
    }
    if (duration <= 0) {
      if (delay > 0) timerId = setTimeout(function () { update(1); finish(true); }, delay);
      else { update(1); finish(true); }
      return handle;
    }
    var frame = function (ts) {
      if (cancelled) return;
      if (!startTs) startTs = ts;
      var p = (ts - startTs) / duration;
      if (p >= 1) { update(1); finish(true); return; }
      update(p);
      rafId = raf(frame);
    };
    timerId = setTimeout(function () {
      if (cancelled) return;
      rafId = raf(frame);
    }, delay);
    return handle;
  }
  M.tween = tween;

  /* =========================================================================
     3 · 数字动画 count-up
     ========================================================================= */
  var NUM_RE = /^([^0-9+\-]*)([+\-]?\d[\d,]*(?:\.\d+)?)(.*)$/;
  function parseNumericText(text) {
    if (text == null) return null;
    var s = String(text).replace(/\u00a0/g, ' ').trim();
    if (!s) return null;
    var m = NUM_RE.exec(s);
    if (!m) return null;
    var num = parseFloat(m[2].replace(/,/g, ''));
    if (!isFinite(num)) return null;
    var decPart = m[2].split('.')[1] || '';
    return {
      prefix: m[1], num: num, suffix: m[3],
      decimals: Math.min(decPart.length, 4),
      grouped: m[2].indexOf(',') >= 0
    };
  }
  function formatNum(v, dec, grouped) {
    var s = (Math.round(v * Math.pow(10, dec)) / Math.pow(10, dec)).toFixed(dec);
    if (grouped) {
      var parts = s.split('.');
      parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
      s = parts.join('.');
    }
    return s;
  }
  function findNumberNode(el) {
    if (!el) return null;
    var kids = el.childNodes;
    for (var i = 0; i < kids.length; i++) {
      var n = kids[i];
      if (n.nodeType === 3) {
        var parsed = parseNumericText(n.nodeValue);
        if (parsed) { parsed.node = n; return parsed; }
      }
    }
    return null;
  }
  function markCountDone(el) {
    if (!el) return;
    addClass(el, 'm-count');
    addClass(el, 'm-count-done');
  }

  /**
   * animateNumber(el, from, to, opts)
   * - 默认自动识别 el 内第一个数字文本节点（如 .kpi-val 的 "54" + <small> 单位）
   * - opts: {from, to, duration=600, delay, decimals, prefix, suffix, grouped,
   *          pop=true, respectReduced, onDone}
   */
  M.animateNumber = function (el, from, to, opts) {
    opts = opts || {};
    if (!el) return Promise.resolve({ done: false });
    var parsed = findNumberNode(el);
    var start, end, dec, grouped, prefix, suffix, node;
    if (parsed) {
      node = parsed.node;
      start = opts.from != null ? Number(opts.from) : (from != null ? Number(from) : 0);
      end = opts.to != null ? Number(opts.to) : (to != null ? Number(to) : parsed.num);
      dec = opts.decimals != null ? opts.decimals : parsed.decimals;
      grouped = opts.grouped != null ? opts.grouped : parsed.grouped;
      prefix = opts.prefix != null ? opts.prefix : parsed.prefix;
      suffix = opts.suffix != null ? opts.suffix : parsed.suffix;
    } else if (el.children && el.children.length) {
      return Promise.resolve({ done: false });
    } else {
      start = opts.from != null ? Number(opts.from) : (from != null ? Number(from) : 0);
      end = opts.to != null ? Number(opts.to) : (to != null ? Number(to) : 0);
      dec = opts.decimals == null ? (Number.isInteger(end) ? 0 : 2) : opts.decimals;
      grouped = opts.grouped !== false;
      prefix = opts.prefix || '';
      suffix = opts.suffix || '';
      node = null;
    }
    addClass(el, 'm-count');
    if (!node) { parseNumericText(el.textContent) || (el.textContent = '0'); }
    var duration = opts.duration == null ? 600 : opts.duration;
    var reduced = opts.respectReduced !== false && prefersReduced();
    var visible = el.getClientRects && el.getClientRects().length > 0;
    if (reduced || !visible) {
      if (node) node.nodeValue = prefix + formatNum(end, dec, grouped) + suffix;
      else el.textContent = prefix + formatNum(end, dec, grouped) + suffix;
      markCountDone(el);
      if (opts.onDone) opts.onDone();
      return Promise.resolve({ done: true });
    }
    var write = function (v) {
      var s = prefix + formatNum(v, dec, grouped) + suffix;
      if (node) node.nodeValue = s; else el.textContent = s;
    };
    write(start);
    var h = tween({
      duration: duration,
      delay: opts.delay || 0,
      easing: opts.easing || 'easeOutCubic',
      respectReduced: false,
      onUpdate: function (p, e) { write(start + (end - start) * e); },
      onComplete: function () {
        write(end);
        if (opts.pop !== false) markCountDone(el);
        if (opts.onDone) opts.onDone();
      }
    });
    return h.finished;
  };

  /* 自动 count-up 白名单（与 product-frontend 约定）：
     .kpi-val / .result-score b / .l1-gauge-foot b / .stat-val / .case-dei b /
     .ws-head-score / [data-m-count]
     不对 .mono 表格数字做 count-up（避免筛选/滚动时抖动）。 */
  var COUNT_SELECTOR = '.kpi-val, .result-score b, .l1-gauge-foot b, .stat-val, .case-dei b, .ws-head-score, [data-m-count]';

  M.countUp = function (root, opts) {
    opts = opts || {};
    var scope = root || doc;
    if (!scope.querySelectorAll) return Promise.resolve([]);
    var els = scope.querySelectorAll(COUNT_SELECTOR);
    var tasks = [];
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (el.__mCounted) continue;
      if (el.getAttribute && el.getAttribute('data-m-count') === 'off') continue;
      var explicit = el.getAttribute ? el.getAttribute('data-m-count') : null;
      var parsed = findNumberNode(el);
      var target;
      if (explicit && /^-?\d[\d,]*(?:\.\d+)?$/.test(String(explicit).trim())) {
        target = Number(String(explicit).replace(/,/g, ''));
        if (!parsed && el.children && el.children.length) { el.__mCounted = true; continue; }
        if (!parsed) {
          // 文本里没有数字（如占位 "—"）：直接替换为数字（仅纯文本元素）
          parsed = { node: null, prefix: '', suffix: '', num: target, decimals: 0, grouped: false };
        }
      } else if (parsed) {
        target = parsed.num;
      } else {
        continue;
      }
      el.__mCounted = true;
      tasks.push(M.animateNumber(el, 0, target, {
        duration: opts.duration == null ? 600 : opts.duration,
        delay: opts.delay || 0,
        pop: opts.pop !== false,
        respectReduced: opts.respectReduced
      }));
    }
    return Promise.all(tasks);
  };

  /* =========================================================================
     4 · staggerIn
     ========================================================================= */
  M.staggerIn = function (els, opts) {
    opts = opts || {};
    var list = toArray(els).filter(function (el) { return el && el.nodeType === 1; });
    if (!list.length) return Promise.resolve();
    var maxIndex = opts.max == null ? 12 : opts.max;
    if (prefersReduced()) {
      list.forEach(function (el) { addClass(el, 'm-stagger-item'); el.style.setProperty('--m-i', '0'); });
      return Promise.resolve();
    }
    list.forEach(function (el, i) {
      el.style.setProperty('--m-i', String(Math.min(i, maxIndex)));
      addClass(el, 'm-stagger-item');
      el.__mStagger = true;
    });
    var span = Math.min(list.length - 1, maxIndex) * (opts.stagger == null ? 32 : opts.stagger);
    return new Promise(function (resolve) { setTimeout(resolve, span + 280); });
  };

  /* =========================================================================
     5 · 滚动 reveal（IntersectionObserver）
     ========================================================================= */
  var revealIO = null;
  var revealOpts = { threshold: 0.01, rootMargin: '0px 0px -6% 0px' };
  var revealTimer = 0;
  function ensureRevealIO() {
    if (revealIO) return revealIO;
    if (typeof IntersectionObserver === 'undefined') return null;
    revealIO = new IntersectionObserver(function (entries) {
      for (var i = 0; i < entries.length; i++) {
        var en = entries[i];
        if (!en.isIntersecting) continue;
        var el = en.target;
        addClass(el, 'm-in');
        if (revealIO) revealIO.unobserve(el);
      }
    }, { threshold: revealOpts.threshold, rootMargin: revealOpts.rootMargin });
    return revealIO;
  }
  function observeReveal(el, io) {
    if (!el || el.__mRevealObserved) return;
    el.__mRevealObserved = true;
    addClass(el, 'm-reveal');
    if (prefersReduced() || !io) { addClass(el, 'm-in'); return; }
    io.observe(el);
  }
  /**
   * revealOnScroll(root, opts) — 观察 [data-m-reveal] 与 .m-reveal
   * opts: {timeout=1800, rootMargin, threshold}
   */
  M.revealOnScroll = function (root, opts) {
    opts = opts || {};
    if (opts.rootMargin) revealOpts.rootMargin = opts.rootMargin;
    if (opts.threshold != null) revealOpts.threshold = opts.threshold;
    var scope = root || doc;
    if (!scope.querySelectorAll) return null;
    var io = ensureRevealIO();
    var els = scope.querySelectorAll('[data-m-reveal], .m-reveal');
    var seq = 0;
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (hasClass(el, 'm-in')) { el.__mRevealObserved = true; continue; }
      if (el.__mRevealObserved) continue;
      if (seq < 6) el.style.setProperty('--m-i', String(seq));
      seq++;
      observeReveal(el, io);
    }
    if (revealTimer) clearTimeout(revealTimer);
    revealTimer = setTimeout(function () { M.revealAll(); }, opts.timeout || 1800);
    return io;
  };
  function forceAllVisible(root) {
    var scope = root || doc;
    if (!scope.querySelectorAll) return;
    var els = scope.querySelectorAll('.m-reveal, [data-m-reveal], .m-stagger-item, .m-chart-anim');
    for (var i = 0; i < els.length; i++) addClass(els[i], 'm-in');
  }
  M.revealAll = function (root) {
    var scope = root || doc;
    if (!scope.querySelectorAll) return;
    var els = scope.querySelectorAll('.m-reveal, [data-m-reveal]');
    for (var i = 0; i < els.length; i++) {
      addClass(els[i], 'm-in');
      if (revealIO) revealIO.unobserve(els[i]);
    }
  };
  M.forceAllVisible = forceAllVisible;

  /* =========================================================================
     6 · SVG 描边 draw-in
     ========================================================================= */
  function geomLength(el) {
    try {
      if (el && typeof el.getTotalLength === 'function') {
        var len = el.getTotalLength();
        return isFinite(len) ? len : 0;
      }
    } catch (e) { /* 部分几何元素不支持 */ }
    return 0;
  }
  /**
   * animateSVGPath(el, opts) — 单条路径/线/圆描边动画
   * opts: {duration=720, delay, easing, reverse, onDone}
   */
  M.animateSVGPath = function (el, opts) {
    opts = opts || {};
    if (!el || !el.style) return Promise.resolve();
    if (prefersReduced()) {
      addClass(el, 'm-svg-draw');
      return Promise.resolve();
    }
    var len = opts.length || geomLength(el);
    if (!len) { addClass(el, 'm-svg-fade'); return Promise.resolve(); }
    var start = opts.reverse ? -len : len;
    el.style.strokeDasharray = len + ' ' + len;
    el.style.strokeDashoffset = String(start);
    addClass(el, 'm-path-anim');
    var h = tween({
      duration: opts.duration == null ? 720 : opts.duration,
      delay: opts.delay || 0,
      easing: opts.easing || 'easeOutCubic',
      respectReduced: false,
      onUpdate: function (p, e) { el.style.strokeDashoffset = String(start * (1 - e)); },
      onComplete: function () {
        el.style.strokeDashoffset = '0';
        el.style.strokeDasharray = '';
        removeClass(el, 'm-path-anim');
        addClass(el, 'm-svg-draw');
        if (opts.onDone) opts.onDone();
      }
    });
    return h.finished;
  };

  /**
   * drawSVG(svg, opts) — 对整个 SVG 做描边绘制 + 填充淡入
   * 自动区分：有可见描边 → 描边 draw-in；纯填充图元 → 淡入。
   */
  M.drawSVG = function (svg, opts) {
    opts = opts || {};
    if (!svg || !svg.querySelectorAll) return Promise.resolve();
    if (prefersReduced()) { addClass(svg, 'm-svg-draw'); return Promise.resolve(); }
    addClass(svg, 'm-svg-draw');
    var geoms = svg.querySelectorAll('path, line, polyline, polygon, circle, ellipse, rect');
    var tasks = [];
    var delay = 0;
    for (var i = 0; i < geoms.length && i < 90; i++) {
      var g = geoms[i];
      var cs;
      try { cs = window.getComputedStyle(g); } catch (e) { cs = null; }
      if (!cs) continue;
      var sw = parseFloat(cs.strokeWidth) || 0;
      var stroked = cs.stroke && cs.stroke !== 'none' && sw > 0;
      if (stroked && geomLength(g)) {
        tasks.push(M.animateSVGPath(g, {
          duration: opts.duration == null ? 720 : opts.duration,
          delay: Math.min(i, 24) * (opts.stagger == null ? 26 : opts.stagger) + (opts.delay || 0)
        }));
      } else {
        g.style.animationDelay = (Math.min(i, 24) * 22) + 'ms';
        addClass(g, 'm-svg-fade');
      }
      delay = 0;
    }
    return Promise.all(tasks);
  };
  M.animateSVG = M.drawSVG;

  /* =========================================================================
     7 · 图表 draw-in（canvas 用 CSS 动画，不接管 canvas 绘制）
     ========================================================================= */
  function waitForAnimation(el, fallbackMs) {
    return new Promise(function (resolve) {
      if (!el) { resolve(); return; }
      var done = false;
      var finish = function () {
        if (done) return;
        done = true;
        el.removeEventListener('animationend', onEnd);
        resolve();
      };
      var onEnd = function (e) { if (e && e.target !== el) return; finish(); };
      el.addEventListener('animationend', onEnd);
      setTimeout(finish, fallbackMs || 700);
    });
  }
  M.waitForAnimation = waitForAnimation;

  /**
   * chartAnimation(target, opts)
   * - target: canvas / canvas 包裹容器 / 元素数组
   * - opts: {type: 'wipe|bars|line|radar|gauge|fade|scale', duration=460}
   * - 仅动 CSS（opacity/transform/clip-path），不改 canvas 像素、不重绘，
   *   因此不会与 LF.charts 的绘制/redrawAll 冲突。
   */
  M.chartAnimation = function (target, opts) {
    opts = opts || {};
    var els = toArray(target).filter(function (el) { return el && el.nodeType === 1; });
    if (!els.length) return Promise.resolve();
    var tasks = [];
    els.forEach(function (el) {
      if (prefersReduced()) { removeClass(el, 'm-chart-anim'); return; }
      var kind = opts.type || el.getAttribute('data-m-chart') || 'fade';
      el.setAttribute('data-m-chart', kind);
      if (hasClass(el, 'm-chart-anim')) {
        removeClass(el, 'm-chart-anim');
        void el.offsetWidth; // 重播时的一次性重排（单页图表数 < 8，可接受）
      }
      addClass(el, 'm-animating');
      addClass(el, 'm-chart-anim');
      tasks.push(waitForAnimation(el, (opts.duration || 460) + 120).then(function () {
        removeClass(el, 'm-chart-anim');
        removeClass(el, 'm-animating');
        addClass(el, 'm-chart-done');
      }));
    });
    return Promise.all(tasks);
  };
  M.animateCharts = function (root, opts) {
    var scope = root || doc;
    if (!scope.querySelectorAll) return Promise.resolve();
    var canvases = scope.querySelectorAll('canvas');
    var list = [];
    for (var i = 0; i < canvases.length; i++) {
      var c = canvases[i];
      if (c.__lfDraw || (c.closest && c.closest('.chart-canvas-wrap'))) list.push(c);
    }
    return M.chartAnimation(list, opts);
  };

  /* =========================================================================
     8 · 页面切换（enter / leave）
     ========================================================================= */
  M.enterPage = function (container, opts) {
    opts = opts || {};
    if (!container) return Promise.resolve();
    container.classList.remove('m-page-enter');
    return new Promise(function (resolve) {
      raf(function () {
        raf(function () {
          addClass(container, 'm-page-enter');
          setTimeout(function () {
            removeClass(container, 'm-page-enter');
            resolve();
          }, (opts.duration || 280) + 40);
        });
      });
    });
  };
  /**
   * pageTransition(viewEl, renderFn, opts) — 离场 → 渲染 → 入场
   * opts: {leave=110, scrollTop=true, duration}
   * 快速连点同一容器时只保留最后一次（token 竞态保护）。
   */
  M.pageTransition = function (container, renderFn, opts) {
    opts = opts || {};
    if (typeof renderFn !== 'function') return Promise.resolve(false);
    container = container || doc.getElementById('view') || bodyEl;
    var token = (container.__mToken || 0) + 1;
    container.__mToken = token;
    if (prefersReduced() || opts.leave === false) {
      renderFn();
      M.enterPage(container, opts);
      return Promise.resolve(true);
    }
    addClass(container, 'm-page-leaving');
    return new Promise(function (resolve) {
      setTimeout(function () {
        if (container.__mToken !== token) { resolve(false); return; }
        try {
          renderFn();
        } catch (err) {
          container.classList.remove('m-page-leaving');
          resolve(false);
          throw err;
        }
        if (opts.scrollTop !== false) {
          var sp = getScrollParent(container);
          if (sp) sp.scrollTop = 0;
          else if (container.scrollTop) container.scrollTop = 0;
          else window.scrollTo(0, 0);
        }
        removeClass(container, 'm-page-leaving');
        M.enterPage(container, opts);
        resolve(true);
      }, opts.leave == null ? 110 : opts.leave);
    });
  };

  /* =========================================================================
     8.5 · 配方（Round4）：量表向导步骤切换 / 脚本时间轴分段 reveal
     ========================================================================= */
  /**
   * wizardStep(container, renderFn, {direction:'forward'|'back', leave=110, scrollTop})
   * - 旧步 120ms 侧移淡出 → renderFn() 渲染新步 → 新步 240ms ease-out 侧移淡入
   * - 快速连点只保留最后一次（token）；reduced-motion 直接切换
   * - DOM：container > .m-wizard-step（每步一个；MOTION 自动加 m-step-in/out-* 类）
   */
  M.wizardStep = function (container, renderFn, opts) {
    opts = opts || {};
    if (!container || typeof renderFn !== 'function') return Promise.resolve(false);
    var dir = opts.direction === 'back' ? 'back' : 'forward';
    var token = (container.__mStepToken || 0) + 1;
    container.__mStepToken = token;
    function findStep() { return container.querySelector('.m-wizard-step') || container.firstElementChild; }
    function resetStepScroll() {
      if (opts.scrollTop === false) return;
      var sp = getScrollParent(container);
      if (sp) sp.scrollTop = 0;
      else { try { container.scrollTop = 0; } catch (e) { /* noop */ } }
    }
    if (prefersReduced() || opts.leave === false) {
      renderFn();
      resetStepScroll();
      return Promise.resolve(true);
    }
    var oldStep = findStep();
    if (oldStep) addClass(oldStep, dir === 'back' ? 'm-step-out-back' : 'm-step-out-forward');
    return new Promise(function (resolve) {
      setTimeout(function () {
        if (container.__mStepToken !== token) { resolve(false); return; }
        try {
          renderFn();
        } catch (err) {
          resolve(false);
          throw err;
        }
        resetStepScroll();
        var step = findStep();
        if (!step) { resolve(true); return; }
        removeClass(step, 'm-step-out-forward');
        removeClass(step, 'm-step-out-back');
        removeClass(step, 'm-step-in-forward');
        removeClass(step, 'm-step-in-back');
        raf(function () {
          raf(function () {
            if (container.__mStepToken !== token) { resolve(false); return; }
            addClass(step, dir === 'back' ? 'm-step-in-back' : 'm-step-in-forward');
            resolve(true);
          });
        });
      }, opts.leave == null ? 120 : opts.leave);
    });
  };

  /**
   * timelineReveal(container, opts) — 脚本时间轴：分秒条 scaleX 生长 + 分秒卡错峰淡入
   * - 自动写 --m-i（.m-timeline-track > * / .m-timeline-items > *）
   * - opts.stagger 默认读 CSS --lf-stagger（45ms）；重播前自动 reset
   * - DOM 约定见 motion.css §21；也支持直接给元素加 .m-timeline-seg/.m-timeline-item
   */
  M.timelineReveal = function (container, opts) {
    opts = opts || {};
    if (!container) return Promise.resolve();
    var segs = toArray(container.querySelectorAll('.m-timeline-track > *, .m-timeline-seg'));
    var items = toArray(container.querySelectorAll('.m-timeline-items > *, .m-timeline-item'));
    var all = segs.concat(items);
    M.timelineReset(container);
    all.forEach(function (el, i) { el.style.setProperty('--m-i', String(Math.min(i, 16))); });
    if (opts.stagger != null) container.style.setProperty('--m-stagger', opts.stagger + 'ms');
    return new Promise(function (resolve) {
      raf(function () {
        raf(function () {
          addClass(container, 'm-timeline-play');
          setTimeout(resolve, (opts.duration || 460) + 140);
        });
      });
    });
  };
  M.timelineReset = function (container) {
    if (!container) return;
    removeClass(container, 'm-timeline-play');
    toArray(container.querySelectorAll('.m-timeline-seg, .m-timeline-item, .m-timeline-track > *, .m-timeline-items > *')).forEach(function (el) {
      el.style.removeProperty('--m-i');
    });
  };
  M.wizard = { step: M.wizardStep };
  M.timeline = { reveal: M.timelineReveal, reset: M.timelineReset };

  /* =========================================================================
     9 · 平滑滚动（自定义 rAF；临时关闭 CSS scroll-behavior 防双缓动）
     ========================================================================= */
  function getScrollParent(el) {
    var p = el && el.parentNode;
    while (p && p !== doc.body && p !== doc.documentElement) {
      var st;
      try { st = window.getComputedStyle(p); } catch (e) { st = null; }
      if (st) {
        var oy = st.overflowY;
        if ((oy === 'auto' || oy === 'scroll' || oy === 'overlay') && p.scrollHeight > p.clientHeight + 1) return p;
      }
      p = p.parentNode;
    }
    return null;
  }
  M.getScrollParent = getScrollParent;
  function scrollTopOf(container) {
    return container ? container.scrollTop : (window.pageYOffset || rootEl.scrollTop || 0);
  }
  function maxScrollOf(container) {
    if (container) return Math.max(0, container.scrollHeight - container.clientHeight);
    return Math.max(0, (rootEl.scrollHeight - window.innerHeight));
  }
  function setScroll(container, top) {
    if (container) container.scrollTop = top;
    else window.scrollTo(0, top);
  }
  /**
   * smoothScrollTo(target, opts)
   * target: Element | selector | Number(绝对 scrollTop)
   * opts: {container, offset=12, duration=420, easing, onDone}
   */
  M.smoothScrollTo = function (target, opts) {
    opts = opts || {};
    var container = opts.container || null;
    var el = null;
    if (typeof target === 'string') { try { el = doc.querySelector(target); } catch (e) { el = null; } }
    else if (target && target.nodeType === 1) el = target;
    if (el && !container) container = getScrollParent(el) || null;
    var containerTop = container ? container.getBoundingClientRect().top : 0;
    var current = scrollTopOf(container);
    var dest;
    if (el) {
      var r = el.getBoundingClientRect();
      dest = current + (r.top - containerTop) - (opts.offset != null ? opts.offset : 12);
    } else if (typeof target === 'number') {
      dest = target;
    } else {
      dest = opts.top != null ? opts.top : 0;
    }
    dest = clamp(dest, 0, maxScrollOf(container));
    if (prefersReduced() || opts.duration === 0) {
      setScroll(container, dest);
      if (opts.onDone) opts.onDone();
      return Promise.resolve();
    }
    var prevContainerBehavior = container ? container.style.scrollBehavior : '';
    var prevRootBehavior = rootEl.style.scrollBehavior;
    if (container) container.style.scrollBehavior = 'auto';
    rootEl.style.scrollBehavior = 'auto';
    var cleanup = function () {
      if (container) container.style.scrollBehavior = prevContainerBehavior;
      rootEl.style.scrollBehavior = prevRootBehavior;
    };
    var h = tween({
      duration: opts.duration == null ? 420 : opts.duration,
      easing: opts.easing || 'easeOutCubic',
      respectReduced: false,
      onUpdate: function (p, e) { setScroll(container, current + (dest - current) * e); },
      onComplete: function () {
        setScroll(container, dest);
        cleanup();
        if (opts.onDone) opts.onDone();
      }
    });
    return h.finished.then(function (res) { cleanup(); return res; });
  };
  M.scrollTo = M.smoothScrollTo;
  M.scrollIntoView = M.smoothScrollTo;

  /* =========================================================================
     10 · 磁吸 hover / 光斑跟随 / 水波纹 / 数值 flash
     ========================================================================= */
  function coarsePointer() {
    return !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
  }
  M.magneticHover = function (el, opts) {
    opts = opts || {};
    if (!el) return function () {};
    if (prefersReduced() || coarsePointer()) return function () {};
    var max = opts.max == null ? 5 : opts.max;
    var strength = opts.strength == null ? 0.42 : opts.strength;
    var cur = { x: 0, y: 0 }, target = { x: 0, y: 0 };
    var rafId = 0, moving = false, destroyed = false;
    function frame() {
      rafId = 0;
      if (destroyed) return;
      cur.x = lerp(cur.x, target.x, strength);
      cur.y = lerp(cur.y, target.y, strength);
      var settled = Math.abs(cur.x - target.x) < 0.05 && Math.abs(cur.y - target.y) < 0.05;
      if (settled) { cur.x = target.x; cur.y = target.y; }
      el.style.transform = (Math.abs(cur.x) < 0.05 && Math.abs(cur.y) < 0.05)
        ? '' : 'translate3d(' + cur.x.toFixed(2) + 'px,' + cur.y.toFixed(2) + 'px,0)';
      if (!settled || moving) rafId = raf(frame);
      else { removeClass(el, 'm-animating'); moving = false; }
    }
    function kick() { if (!rafId) { rafId = raf(frame); addClass(el, 'm-animating'); } }
    function onMove(e) {
      var r = el.getBoundingClientRect();
      target.x = clamp((e.clientX - r.left) / r.width * 2 - 1, -1, 1) * max;
      target.y = clamp((e.clientY - r.top) / r.height * 2 - 1, -1, 1) * max;
      moving = true;
      kick();
    }
    function onLeave() { target.x = 0; target.y = 0; moving = true; kick(); }
    var offs = [on(el, 'pointermove', onMove), on(el, 'pointerleave', onLeave), on(el, 'blur', onLeave)];
    return function () { destroyed = true; offs.forEach(function (f) { f(); }); if (rafId) caf(rafId); el.style.transform = ''; removeClass(el, 'm-animating'); };
  };
  M.magnetic = M.magneticHover;

  M.spotlight = function (el) {
    if (!el) return function () {};
    addClass(el, 'm-spot');
    var rafId = 0, px = 0, py = 0;
    function apply() {
      rafId = 0;
      el.style.setProperty('--m-mx', px.toFixed(1) + 'px');
      el.style.setProperty('--m-my', py.toFixed(1) + 'px');
    }
    var off = on(el, 'pointermove', function (e) {
      if (prefersReduced()) return;
      var r = el.getBoundingClientRect();
      px = e.clientX - r.left; py = e.clientY - r.top;
      if (!rafId) rafId = raf(apply);
    });
    return function () { off(); if (rafId) caf(rafId); };
  };

  M.ripple = function (el, ev, opts) {
    opts = opts || {};
    if (!el || prefersReduced()) return;
    addClass(el, 'm-ripple-host');
    var r = el.getBoundingClientRect();
    var size = Math.max(r.width, r.height) * 2.2 || 100;
    var cx = (ev && ev.clientX != null) ? ev.clientX - r.left : r.width / 2;
    var cy = (ev && ev.clientY != null) ? ev.clientY - r.top : r.height / 2;
    var span = doc.createElement('span');
    span.className = 'm-ripple';
    span.style.width = span.style.height = size.toFixed(0) + 'px';
    span.style.left = (cx - size / 2).toFixed(0) + 'px';
    span.style.top = (cy - size / 2).toFixed(0) + 'px';
    span.style.background = opts.color || 'rgba(53,224,208,.32)';
    el.appendChild(span);
    tween({
      duration: opts.duration == null ? 560 : opts.duration,
      easing: 'easeOutCubic',
      respectReduced: false,
      onUpdate: function (p, e) {
        span.style.transform = 'scale(' + (0.04 + e * 0.96).toFixed(3) + ')';
        span.style.opacity = String(0.55 * (1 - e));
      },
      onComplete: function () { if (span.parentNode) span.parentNode.removeChild(span); }
    });
  };
  M.bindRipple = function (el, opts) {
    if (!el || prefersReduced()) return function () {};
    return on(el, 'pointerdown', function (e) { if (e.button === 0) M.ripple(el, e, opts); });
  };

  M.flash = function (el, opts) {
    if (!el) return;
    opts = opts || {};
    removeClass(el, 'm-flash');
    void el.offsetWidth;
    addClass(el, 'm-flash');
    setTimeout(function () { removeClass(el, 'm-flash'); }, opts.duration || 700);
  };

  /* =========================================================================
     11 · tooltip（单例浮层 + 委托绑定；hover / focus / 键盘 / 自动翻转）
     ========================================================================= */
  var tipEl = null, tipTarget = null, showTimer = 0, hideTimer = 0, tipBound = false, tipWarmed = false;
  function ensureTip() {
    if (tipEl && tipEl.parentNode) return tipEl;
    tipEl = doc.createElement('div');
    tipEl.className = 'm-tip';
    tipEl.setAttribute('role', 'tooltip');
    tipEl.id = 'mTipLayer';
    tipEl.style.visibility = 'hidden';
    bodyEl.appendChild(tipEl);
    return tipEl;
  }
  function tipContent(target) {
    var html = target.getAttribute('data-tip') || target.getAttribute('data-m-tip') || '';
    if (!html) return null;
    return {
      html: html,
      title: target.getAttribute('data-tip-title') || '',
      pos: target.getAttribute('data-tip-pos') || 'auto'
    };
  }
  function positionTip(target) {
    var tip = ensureTip();
    var tr = target.getBoundingClientRect();
    var tw = tip.offsetWidth, th = tip.offsetHeight;
    var gap = 10;
    var vw = window.innerWidth, vh = window.innerHeight;
    var pos = tip.getAttribute('data-pos-opt') || 'auto';
    if (pos === 'auto') {
      pos = (tr.top - th - gap >= 8) ? 'top' : 'bottom';
      if (tr.top - th - gap < 8 && vh - tr.bottom < th + gap + 8 && tr.left - tw - gap >= 8) pos = 'left';
    }
    var top, left, arrow = 'top';
    if (pos === 'top') {
      top = tr.top - th - gap;
      left = tr.left + tr.width / 2 - tw / 2;
    } else if (pos === 'bottom') {
      top = tr.bottom + gap;
      left = tr.left + tr.width / 2 - tw / 2;
      arrow = 'bottom';
    } else if (pos === 'left') {
      top = tr.top + tr.height / 2 - th / 2;
      left = tr.left - tw - gap;
      arrow = 'left';
    } else {
      top = tr.top + tr.height / 2 - th / 2;
      left = tr.right + gap;
      arrow = 'right';
    }
    left = clamp(left, 8, Math.max(8, vw - tw - 8));
    top = clamp(top, 8, Math.max(8, vh - th - 8));
    tip.style.top = Math.round(top) + 'px';
    tip.style.left = Math.round(left) + 'px';
    tip.setAttribute('data-pos', arrow);
  }
  function showTip(target) {
    var c = tipContent(target);
    if (!c) return;
    var tip = ensureTip();
    clearTimeout(hideTimer);
    tipTarget = target;
    // 指针已在同一组 tooltip 之间移动过：后续 tooltip 直接瞬时出现（避免工具栏发涩）
    var quick = tipWarmed;
    tipWarmed = true;
    tip.classList.toggle('m-tip-instant', quick);
    tip.innerHTML = (c.title ? '<span class="m-tip-t">' + escapeHtml(c.title) + '</span>' : '') +
      '<span class="m-tip-b">' + sanitizeTip(c.html) + '</span><i class="m-tip-a"></i>';
    tip.setAttribute('data-pos-opt', c.pos);
    tip.style.visibility = 'hidden';
    tip.classList.remove('m-in');
    tip.style.top = '-9999px'; tip.style.left = '-9999px';
    // 先布局测量再定位（display 一直是 block，避免 display:none 的 reflow）
    positionTip(target);
    tip.style.visibility = 'visible';
    raf(function () {
      raf(function () {
        if (tipTarget !== target) return;
        positionTip(target);
        addClass(tip, 'm-in');
      });
    });
  }
  function hideTip(force) {
    clearTimeout(showTimer);
    if (!tipEl || !tipTarget) return;
    if (force) { tipTarget = null; tipEl.classList.remove('m-in'); tipEl.style.visibility = 'hidden'; return; }
    clearTimeout(hideTimer);
    hideTimer = setTimeout(function () {
      tipTarget = null;
      if (tipEl) {
        tipEl.classList.remove('m-in');
        setTimeout(function () { if (tipEl && !tipTarget) tipEl.style.visibility = 'hidden'; }, 180);
      }
    }, 70);
  }
  function closestTipEl(node) {
    while (node && node !== doc.body) {
      if (node.nodeType === 1 && (node.getAttribute('data-tip') || node.getAttribute('data-m-tip'))) return node;
      node = node.parentNode;
    }
    return null;
  }
  function bindTooltipOnce() {
    if (tipBound || !bodyEl) return;
    tipBound = true;
    on(doc, 'mouseover', function (e) {
      var t = closestTipEl(e.target);
      if (!t || t === tipTarget) return;
      clearTimeout(showTimer);
      clearTimeout(hideTimer);
      showTimer = setTimeout(function () { showTip(t); }, 130);
    });
    on(doc, 'mouseout', function (e) {
      var t = closestTipEl(e.target);
      if (!t) return;
      var to = e.relatedTarget;
      if (to && t.contains(to)) return;
      clearTimeout(showTimer);
      hideTip();
    });
    on(doc, 'focusin', function (e) {
      var t = closestTipEl(e.target);
      if (t) showTip(t);
    });
    on(doc, 'focusout', function (e) {
      if (closestTipEl(e.target)) hideTip();
    });
    on(doc, 'keydown', function (e) { if (e.key === 'Escape') hideTip(true); });
    on(window, 'scroll', function () { if (tipTarget) hideTip(true); }, true);
    on(window, 'resize', function () { if (tipTarget) positionTip(tipTarget); });
  }
  M.tooltip = {
    bind: function () { bindTooltipOnce(); return M.tooltip; },
    show: function (el) { showTip(el); return M.tooltip; },
    hide: function (force) { hideTip(force !== false); return M.tooltip; },
    attach: function (el, content, opts) {
      if (!el) return M.tooltip;
      opts = opts || {};
      el.setAttribute('data-tip', content || '');
      if (opts.title) el.setAttribute('data-tip-title', opts.title);
      if (opts.pos) el.setAttribute('data-tip-pos', opts.pos);
      addClass(el, 'm-tip-trigger');
      return M.tooltip;
    },
    refresh: function () { if (tipTarget) positionTip(tipTarget); return M.tooltip; }
  };

  /* =========================================================================
     12 · ink 滑条（seg / tabs 选项切换）
     ========================================================================= */
  M.inkBar = function (container, opts) {
    opts = opts || {};
    if (!container) return null;
    var activeSel = opts.active || '.active';
    container.classList.add('m-ink-wrap');
    var ink = null;
    for (var i = 0; i < container.children.length; i++) {
      if (hasClass(container.children[i], 'm-ink')) { ink = container.children[i]; break; }
    }
    if (!ink) {
      ink = doc.createElement('span');
      ink.className = 'm-ink';
      ink.setAttribute('aria-hidden', 'true');
      container.insertBefore(ink, container.firstChild);
    }
    var update = function () {
      var btn = null;
      try { btn = container.querySelector(activeSel) || container.querySelector('button.active, [aria-selected="true"], .is-active'); } catch (e) { btn = null; }
      if (!btn) { container.classList.remove('m-ink-ready'); return; }
      ink.style.width = btn.offsetWidth + 'px';
      ink.style.height = btn.offsetHeight + 'px';
      ink.style.transform = 'translate3d(' + btn.offsetLeft + 'px,' + btn.offsetTop + 'px,0)';
      container.classList.add('m-ink-ready');
    };
    update();
    raf(update);
    var offClick = on(container, 'click', function () { raf(update); setTimeout(update, 60); });
    var offResize = on(window, 'resize', function () { raf(update); });
    var mo = null;
    if (window.MutationObserver) {
      mo = new MutationObserver(function () { raf(update); });
      mo.observe(container, { attributes: true, subtree: true, attributeFilter: ['class', 'aria-selected'] });
    }
    return {
      update: update,
      destroy: function () { offClick(); offResize(); if (mo) mo.disconnect(); if (ink.parentNode) ink.parentNode.removeChild(ink); }
    };
  };

  /* =========================================================================
     13 · 拖拽上传高亮 / 进度条
     ========================================================================= */
  M.dropzone = function (el, opts) {
    opts = opts || {};
    if (!el) return { destroy: function () {} };
    var depth = 0;
    function fire(name, e) { if (opts[name]) { try { opts[name](e); } catch (err) { } } }
    function enter(e) { e.preventDefault(); depth++; el.classList.add('is-drag'); el.classList.remove('drag'); fire('onEnter', e); }
    function over(e) {
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
      fire('onOver', e);
    }
    function leave(e) {
      depth = Math.max(0, depth - 1);
      if (depth === 0) { el.classList.remove('is-drag'); fire('onLeave', e); }
    }
    function drop(e) {
      depth = 0;
      el.classList.remove('is-drag');
      e.preventDefault();
      fire('onDrop', e);
    }
    var offs = [
      on(el, 'dragenter', enter),
      on(el, 'dragover', over),
      on(el, 'dragleave', leave),
      on(el, 'drop', drop)
    ];
    return { destroy: function () { offs.forEach(function (f) { f(); }); el.classList.remove('is-drag'); } };
  };

  M.progress = function (el, value, opts) {
    opts = opts || {};
    if (!el) return;
    if (opts.label != null) el.setAttribute('aria-valuenow', String(opts.label));
    el.setAttribute('role', 'progressbar');
    el.setAttribute('aria-valuemin', '0');
    el.setAttribute('aria-valuemax', String(opts.max == null ? 1 : opts.max));
    var p = clamp(Number(value) || 0, 0, opts.max == null ? 1 : opts.max);
    var ratio = opts.max == null ? p : p / opts.max;
    el.style.setProperty('--m-p', String(ratio));
    el.setAttribute('aria-valuenow', String(opts.max == null ? Math.round(ratio * 100) : Math.round(p)));
    if (opts.text != null) {
      var lab = el.parentNode && el.parentNode.querySelector ? el.parentNode.querySelector('.m-progress-label b') : null;
      if (lab) lab.textContent = opts.text;
    }
  };
  M.indeterminate = function (el, flag) {
    if (!el) return;
    el.classList.toggle('is-indeterminate', flag !== false);
  };

  /* =========================================================================
     14 · animateOut（抽屉/弹窗/Toast 离场；等待 animationend 再移除）
     ========================================================================= */
  M.animateOut = function (el, opts) {
    opts = opts || {};
    if (!el) return Promise.resolve();
    if (prefersReduced()) {
      if (opts.remove !== false && el.parentNode) el.parentNode.removeChild(el);
      if (opts.onDone) opts.onDone();
      return Promise.resolve();
    }
    var cls = opts.className || 'm-leave';
    addClass(el, cls);
    return waitForAnimation(el, opts.duration || 320).then(function () {
      removeClass(el, cls);
      if (opts.remove !== false && el.parentNode) el.parentNode.removeChild(el);
      if (opts.onDone) opts.onDone();
    });
  };

  /* =========================================================================
     15 · 自动增强（页面渲染后挂载动效）
     ========================================================================= */
  var REVEAL_SELECTOR = [
    '.page > .page-head',
    '.page > .panel',
    '.page > .stack > .panel',
    '.page > .grid > .panel',
    '.page > .grid-2 > .panel',
    '.page > .grid-3 > .panel',
    '.page > .grid-4 > .panel',
    '.page > .grid-23 > .panel',
    '.page > .grid-12 > .panel',
    '[data-m-reveal]'
  ].join(', ');

  function enhance(root) {
    var scope = root && root.querySelectorAll ? root : doc;
    // 1) 数字（先于 reveal：数字动画在卡片出现过程中进行）
    try { M.countUp(scope); } catch (e) { }
    // 2) 滚动 reveal（一级区块）
    try {
      var sections = scope.querySelectorAll(REVEAL_SELECTOR);
      if (sections.length) {
        for (var s = 0; s < sections.length; s++) {
          if (!sections[s].__mRevealObserved) sections[s].classList.add('m-reveal');
        }
        var io = ensureRevealIO();
        for (var s2 = 0; s2 < sections.length; s2++) {
          var sec = sections[s2];
          if (sec.__mRevealObserved) continue;
          sec.__mRevealObserved = true;
          if (prefersReduced() || !io) { addClass(sec, 'm-in'); continue; }
          if (s2 < 6) sec.style.setProperty('--m-i', String(s2));
          io.observe(sec);
        }
        if (sections.length) {
          if (revealTimer) clearTimeout(revealTimer);
          revealTimer = setTimeout(function () { M.revealAll(scope); }, 1800);
        }
      }
    } catch (e) { }
    // 3) 卡片 stagger（KPI 宫格 + [data-m-stagger]）
    try {
      var groups = scope.querySelectorAll('.grid-kpis, [data-m-stagger]');
      for (var g = 0; g < groups.length; g++) {
        var group = groups[g];
        if (group.__mStaggerDone) continue;
        var kids = toArray(group.children);
        var pending = kids.filter(function (k) { return !hasClass(k, 'm-stagger-item'); });
        if (!pending.length) continue;
        group.__mStaggerDone = true;
        M.staggerIn(kids);
      }
    } catch (e) { }
    // 4) 图表 draw-in（canvas 由 charts.js 挂 __lfDraw；不改像素、不重绘）
    try {
      var canvases = scope.querySelectorAll('canvas');
      var chartList = [];
      for (var c = 0; c < canvases.length; c++) {
        var cv = canvases[c];
        if (cv.__lfDraw || (cv.closest && cv.closest('.chart-canvas-wrap'))) chartList.push(cv);
      }
      if (chartList.length) M.chartAnimation(chartList);
    } catch (e) { }
    // 5) SVG 结构图（opt-in：data-m-draw）
    try {
      var svgs = scope.querySelectorAll('svg[data-m-draw]');
      for (var sv = 0; sv < svgs.length; sv++) {
        if (svgs[sv].__mDrawn) continue;
        svgs[sv].__mDrawn = true;
        M.drawSVG(svgs[sv]);
      }
    } catch (e) { }
    // 6) ink 滑条（opt-in：data-m-ink）
    try {
      var inks = scope.querySelectorAll('[data-m-ink]');
      for (var k = 0; k < inks.length; k++) {
        if (!inks[k].__mInk) inks[k].__mInk = M.inkBar(inks[k]);
        else if (inks[k].__mInk && inks[k].__mInk.update) inks[k].__mInk.update();
      }
    } catch (e) { }
    // 7) 磁吸 / 水波纹 / 光斑（opt-in data-*）
    try {
      var mags = scope.querySelectorAll('[data-m-magnetic]');
      for (var m = 0; m < mags.length; m++) {
        if (!mags[m].__mMagnetic) mags[m].__mMagnetic = M.magneticHover(mags[m]);
      }
      var rips = scope.querySelectorAll('[data-m-ripple]');
      for (var rp = 0; rp < rips.length; rp++) {
        if (!rips[rp].__mRipple) rips[rp].__mRipple = M.bindRipple(rips[rp]);
      }
      var spots = scope.querySelectorAll('[data-m-spot]');
      for (var sp = 0; sp < spots.length; sp++) {
        if (!spots[sp].__mSpot) spots[sp].__mSpot = M.spotlight(spots[sp]);
      }
    } catch (e) { }
  }
  M.enhance = enhance;

  var viewObserver = null;
  function observeView() {
    var view = doc.getElementById('view');
    if (view && !viewObserver && window.MutationObserver) {
      viewObserver = new MutationObserver(function (records) {
        var added = false;
        for (var i = 0; i < records.length; i++) {
          if (records[i].addedNodes && records[i].addedNodes.length) { added = true; break; }
        }
        if (added) enhance(view);
      });
      viewObserver.observe(view, { childList: true, subtree: true });
    }
    // hash 路由兜底（app.js 渲染可能发生在同帧；双 rAF 后补挂）
    on(window, 'hashchange', function () {
      raf(function () { raf(function () { enhance(doc.getElementById('view') || doc); }); });
    });
  }
  M.observe = observeView;

  var started = false;
  M.autoInit = function () {
    if (started) return M;
    started = true;
    addClass(rootEl, 'm-js');
    bindTooltipOnce();
    enhance(doc);
    observeView();
    // 首次 API 数据重渲染后（app.js boot 内 re-render）再补一次
    setTimeout(function () { enhance(doc.getElementById('view') || doc); }, 600);
    return M;
  };

  M.destroy = function () {
    if (viewObserver) { viewObserver.disconnect(); viewObserver = null; }
    if (revealIO) { revealIO.disconnect(); revealIO = null; }
    started = false;
    return M;
  };

  /* =========================================================================
     16 · 性能工具（供页面/QA 复用）
     ========================================================================= */
  M.raf = raf;
  M.caf = caf;
  M.nextFrame = function () { return new Promise(function (res) { raf(function () { res(now()); }); }); };
  M.onFrame = function (fn) {
    var id = 0, cancelled = false;
    function loop(ts) { if (cancelled) return; fn(ts); id = raf(loop); }
    id = raf(loop);
    return function () { cancelled = true; if (id) caf(id); };
  };
  M.debounce = function (fn, wait) {
    var t = 0;
    return function () {
      var ctx = this, args = arguments;
      clearTimeout(t);
      t = setTimeout(function () { fn.apply(ctx, args); }, wait == null ? 160 : wait);
    };
  };
  M.throttle = function (fn, wait) {
    var last = 0, timer = 0, pendArgs = null, pendCtx = null;
    return function () {
      var t = now(), ctx = this, args = arguments;
      if (t - last >= wait) { last = t; fn.apply(ctx, args); }
      else {
        pendArgs = args; pendCtx = ctx;
        if (!timer) {
          timer = setTimeout(function () {
            timer = 0; last = now();
            fn.apply(pendCtx, pendArgs);
          }, wait - (t - last));
        }
      }
    };
  };
  M.time = function (fn) {
    var t0 = now();
    var result = fn();
    return { ms: now() - t0, result: result };
  };
  M.perf = { entries: [], measure: function (name, fn) {
    var r = M.time(fn);
    M.perf.entries.push({ name: name, ms: r.ms, t: now() });
    return r;
  }, report: function () { return M.perf.entries.slice(); } };

  /* =========================================================================
     17 · 元信息 & 启动
     ========================================================================= */
  M.version = VERSION;
  M.__loaded = true;
  M.easing = E;
  M.COUNT_SELECTOR = COUNT_SELECTOR;
  M.setReduced = setReduced;
  M.prefersReduced = prefersReduced;
  M.start = M.autoInit;

  // 兼容前端既有命名空间：window.LF.motion / window.LF.MOTION
  window.LF = window.LF || {};
  window.LF.motion = M;
  window.LF.MOTION = M;

  if (doc.readyState === 'loading') {
    doc.addEventListener('DOMContentLoaded', function () { M.autoInit(); }, { once: true });
  } else {
    M.autoInit();
  }
})();
