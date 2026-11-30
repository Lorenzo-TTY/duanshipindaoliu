/* =============================================================================
   LIVEFLOW Quant Studio · api.js
   Local /api client with timeout + graceful degradation to built-in frozen data.
   No external network access except the local product server (and the DeepSeek
   proxy it exposes at /api/chat). API payload always wins over fallback data.
   ========================================================================== */
(function () {
  'use strict';
  var LF = (window.LF = window.LF || {});
  var api = (LF.api = LF.api || {});

  var CFG = {
    timeout: 8000,
    analyzeTimeout: 120000,
    decomposeTimeout: 180000,
    chatTimeout: 150000,
    storageKey: 'lf.deepseek.settings.v1'
  };
  api.CFG = CFG;

  var state = {
    online: false,
    checked: false,
    health: null,
    deepseekEnabled: false,
    deepseekMode: 'offline',
    source: 'offline',       // 'api' | 'offline'
    lastError: null,
    skillVersion: '2.0.0-frozen',
    modelVersion: '2.0.0-frozen'
  };
  api.state = state;

  function fallback() { return window.LF_DATA || { meta: {}, samples: [], model: {}, cases: {}, skill: {}, workbench: {} }; }
  api.fallback = fallback;

  function emitStatus() {
    try { document.dispatchEvent(new CustomEvent('lf:status', { detail: state })); } catch (e) { /* noop */ }
  }

  function isHttp() {
    return /^https?:$/.test(location.protocol);
  }

  function url(path) {
    if (!isHttp()) return path; // file:// → will fail fast and degrade
    return path;
  }

  function apiError(code, message, nextSteps) {
    var e = new Error(message || '请求失败');
    e.code = code || 'NETWORK_ERROR';
    e.next_steps = nextSteps || [];
    return e;
  }

  /* unified fetch with timeout + JSON parsing + error shape */
  function providerOn() {
    try { if (window.LF && LF.mode && typeof LF.mode.isProvider === 'function') return !!LF.mode.isProvider(); } catch (e) { /* noop */ }
    try { return /(?:^|[?&])provider=1(?:&|$)/.test(location.search) || sessionStorage.getItem('lf_provider_v1') === '1'; } catch (e2) { return false; }
  }
  function request(path, opts) {
    opts = opts || {};
    if (providerOn() && path.indexOf('/api/') === 0) {
      path = path + (path.indexOf('?') >= 0 ? '&' : '?') + 'provider=1';
      opts.headers = Object.assign({}, opts.headers || {}, { 'X-Provider': '1' });
    }
    var ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    var timer = null;
    var timeout = opts.timeout || CFG.timeout;
    var init = {
      method: opts.method || 'GET',
      headers: Object.assign({ 'Accept': 'application/json' }, opts.headers || {}),
      cache: 'no-store'
    };
    if (ctrl) init.signal = ctrl.signal;
    if (opts.body !== undefined) {
      if (opts.raw) {
        init.body = opts.body;
      } else {
        init.headers['Content-Type'] = 'application/json';
        init.body = JSON.stringify(opts.body);
      }
    }
    return new Promise(function (resolve, reject) {
      timer = setTimeout(function () {
        if (ctrl) ctrl.abort();
        reject(apiError('TIMEOUT', '请求超时（' + Math.round(timeout / 1000) + 's）：' + path, ['确认本机服务已启动（start.bat）', '检查端口 8787 是否被占用', '重试或使用内置数据']));
      }, timeout);
      fetch(url(path), init).then(function (res) {
        var ct = res.headers.get('content-type') || '';
        var parse = ct.indexOf('json') >= 0 ? res.json() : res.text();
        return parse.then(function (payload) { return { res: res, payload: payload }; });
      }).then(function (out) {
        clearTimeout(timer);
        var res = out.res, payload = out.payload;
        if (!res.ok) {
          var detail = payload && typeof payload === 'object' ? payload : {};
          var msg = detail.message || ('HTTP ' + res.status + ' ' + (res.statusText || ''));
          var code = detail.code || ('HTTP_' + res.status);
          var steps = detail.next_steps || [];
          if (res.status === 404) steps = steps.concat(['该接口可能尚未实现，前端将使用内置冻结数据']);
          reject(apiError(code, msg, steps));
          return;
        }
        // unwrap {ok:true,data} envelope when present
        var data = payload;
        if (payload && typeof payload === 'object' && 'ok' in payload && 'data' in payload) {
          if (payload.ok === false) {
            reject(apiError(payload.code || 'API_ERROR', payload.message || '服务返回错误', payload.next_steps || []));
            return;
          }
          data = payload.data;
        }
        resolve(data);
      }).catch(function (err) {
        clearTimeout(timer);
        if (err && err.code) { reject(err); return; }
        if (err && err.name === 'AbortError') { reject(apiError('TIMEOUT', '请求超时：' + path, ['确认本机服务已启动'])); return; }
        reject(apiError('NETWORK_ERROR', '无法连接本机 API（' + path + '）', ['运行 start.bat 启动本地服务', '确认服务端口与浏览器地址一致', '当前将使用内置冻结数据（离线数据）']));
      });
    });
  }
  api.request = request;
  api.get = function (p, opts) { return request(p, Object.assign({ method: 'GET' }, opts || {})); };
  api.post = function (p, body, opts) { return request(p, Object.assign({ method: 'POST', body: body || {} }, opts || {})); };

  /* --------------------------------------------------------------- health */
  api.health = function () {
    return api.get('/api/health', { timeout: 3500 }).then(function (h) {
      state.health = h || {};
      state.online = true;
      state.checked = true;
      state.lastError = null;
      state.source = 'api';
      state.skillVersion = h.skill_version || h.skillVersion || state.skillVersion;
      state.modelVersion = h.model_version || h.modelVersion || state.modelVersion;
      state.deepseekEnabled = !!(h.deepseek_enabled || h.deepseekEnabled);
      state.deepseekMode = h.deepseek_mode || h.mode || (state.deepseekEnabled ? 'deepseek' : 'offline');
      emitStatus();
      return h;
    }).catch(function (err) {
      state.online = false;
      state.checked = true;
      state.health = null;
      state.lastError = err;
      state.source = 'offline';
      state.deepseekEnabled = false;
      state.deepseekMode = 'offline';
      emitStatus();
      throw err;
    });
  };

  /* --------------------------------------------------------------- merge helpers */
  function first() {
    for (var i = 0; i < arguments.length; i++) {
      var v = arguments[i];
      if (v !== undefined && v !== null && v !== '') return v;
    }
    return undefined;
  }
  api.first = first;

  function normIntent(v) {
    if (v == null) return v;
    if (typeof v === 'object') v = first(v.family, v.primary, v.id, v.label);
    v = String(v);
    if (v === 'B1' || v === 'B2') return 'B';
    return v.toUpperCase();
  }

  function mergeSample(base, src) {
    if (!src || typeof src !== 'object') return base;
    var out = Object.assign({}, base);
    var arch = src.archetype_model || src.archetype;
    if (arch && typeof arch === 'object') arch = first(arch.primary, arch.id, arch.label);
    var intent = normIntent(src.intent_model || src.intent);
    var tier = first(src.tier, src.deitier, src.DEI_tier, src.dei_tier);
    var dei = first(src.dei, src.DEI, src.dei_class, src.DEI_class, src.deiClass);
    var dims = first(src.Z, src.dims, src.dimensions);
    var inds = first(src.I, src.indicators, src.ind_values);
    var label = first(src.archetype_label, src.archetypeLabel);
    if (src.fid != null) out.fid = src.fid;
    if (src.batch != null) out.batch = src.batch;
    if (src.brand != null) out.brand = src.brand;
    if (src.category != null) out.category = src.category;
    if (first(src.duration_s, src.duration) != null) out.duration_s = first(src.duration_s, src.duration);
    if (arch != null) {
      out.archetype = String(arch).slice(0, 2);
      out.archetype_label = label || (fallback().model && fallback().model.arch_names ? fallback().model.arch_names[out.archetype] : out.archetype);
    }
    if (src.archetype_detected || (src.archetype && src.archetype !== arch)) out.archetype_detected = String(src.archetype_detected || src.archetype).slice(0, 2);
    if (src.archetype_label_detected) out.archetype_label_detected = src.archetype_label_detected;
    if (intent != null) out.intent = intent;
    if (first(src.intent_label, src.intentLabel, src.intent_name) != null) out.intent_label = first(src.intent_label, src.intentLabel, src.intent_name);
    if (src.y_share_pct != null) {
      out.y = Number(src.y_share_pct);
    } else if (src.y_share != null) {
      var yv = Number(src.y_share);
      out.y = yv <= 1 ? Math.round(yv * 1000) / 10 : yv;
    } else if (first(src.y, src.Y) != null) {
      out.y = first(src.y, src.Y);
    }
    if (src.y_metric) out.y_metric = src.y_metric;
    if (src.y_metric_label) out.y_metric_label = src.y_metric_label;
    if (src.y_share_label) out.y_share_label = src.y_share_label;
    if (src.y_share_conf) out.y_conf = src.y_share_conf;
    if (src.y_conf != null) out.y_conf = src.y_conf;
    if (first(src.grade, src.data_grade) != null) out.grade = first(src.grade, src.data_grade);
    if (first(src.sem, src.semantic) != null) out.sem = first(src.sem, src.semantic);
    if (src.train_set != null) out.train_set = src.train_set;
    // dual-caliber DEI: /api/samples gives dei (measured) + dei_demo (content proxy)
    if (src.dei_measured != null) out.dei_measured = Number(src.dei_measured);
    if (src.dei_content != null) out.dei_content = Number(src.dei_content);
    if (src.dei_demo != null && src.dei_content == null) {
      out.dei_content = Number(src.dei_demo);
      if (src.tier_demo) out.tier_content = String(src.tier_demo).slice(0, 1).toUpperCase();
    }
    if (src.dei_measured_tier || src.dei_tier) out.tier_measured = String(src.dei_measured_tier || src.dei_tier).slice(0, 1).toUpperCase();
    if (src.dei_content_tier) out.tier_content = String(src.dei_content_tier).slice(0, 1).toUpperCase();
    if (src.dei_measured_tier || src.dei_tier) out.tier = String(src.dei_measured_tier || src.dei_tier).slice(0, 1).toUpperCase();
    else if (tier != null) out.tier = String(tier).slice(0, 1).toUpperCase();
    if (src.tier_label) out.tier_label = src.tier_label;
    if (src.dei_global != null) out.dei_global = Number(src.dei_global);
    if (first(src.dei_global, src.DEI_global, src.deiGlobal) != null && src.dei_global == null) out.dei_global = Number(first(src.dei_global, src.DEI_global, src.deiGlobal));
    if (src.dei_coverage != null) out.coverage = Number(src.dei_coverage);
    if (first(src.coverage, src.DEI_coverage) != null && src.dei_coverage == null) out.coverage = Number(first(src.coverage, src.DEI_coverage));
    if (src.dei_valid != null) out.valid = !!src.dei_valid;
    else if (src.valid != null) out.valid = !!(src.valid === true || src.valid === 1 || src.valid === 'True' || src.valid === 'true');
    if (src.v1_score != null) out.v1 = Number(src.v1_score);
    else if (src.v1 != null) out.v1 = Number(src.v1);
    if (src.v1_tier) out.v1_tier = src.v1_tier;
    if (src.archetype_detected || (src.archetype && src.archetype !== arch)) out.archetype_detected = String(src.archetype_detected || src.archetype).slice(0, 2);
    if (src.archetype_label_detected) out.archetype_label_detected = src.archetype_label_detected;
    if (dims && typeof dims === 'object') {
      var canonical = { share: null, efficiency: null, scale_capacity: null, traffic_ability: null };
      var alias = { 'D-A': 'share', 'D-B': 'efficiency', 'D-C': 'scale_capacity', 'D-D': 'traffic_ability' };
      Object.keys(canonical).forEach(function (k) { if (dims[k] != null) canonical[k] = Number(dims[k]); });
      Object.keys(alias).forEach(function (k) { if (dims[k] != null) canonical[alias[k]] = Number(dims[k]); });
      if (Object.keys(canonical).some(function (k) { return canonical[k] != null; })) out.Z = canonical;
    }
    if (inds && typeof inds === 'object' && !Array.isArray(inds)) {
      var convI = {};
      Object.keys(inds).forEach(function (k) {
        var iv = inds[k];
        if (iv && typeof iv === 'object') convI[k] = iv.pct != null ? Number(iv.pct) : (iv.value != null ? Number(iv.value) : null);
        else convI[k] = iv == null ? null : Number(iv);
      });
      out.I = Object.assign({}, base.I || {}, convI);
    }
    if (src.dual_label != null) out.dual_label = src.dual_label;
    if (src.featured != null) out.featured = !!src.featured;
    if (src.tier_plain) out.tier_plain = src.tier_plain;
    if (src.P && typeof src.P === 'object') out.P = Object.assign({}, base.P || {}, src.P);
    if (src.W && typeof src.W === 'object') out.W = Object.assign({}, base.W || {}, src.W);
    if (src.content && typeof src.content === 'object') out.content = Object.assign({}, base.content || {}, src.content);
    if (src.features && typeof src.features === 'object') out.features = src.features;
    if (src.stage_timeline || src.decomposition) out.stage_timeline = first(src.stage_timeline, base.stage_timeline);
    if (src.advice) out.advice = src.advice;
    if (src.source) out.source = src.source;
    if (src.report_url) out.report_url = src.report_url;
    return out;
  }
  api.mergeSample = mergeSample;

  function mergeById(baseArr, srcArr, keyFn) {
    if (!Array.isArray(srcArr) || !srcArr.length) return baseArr;
    var byKey = {};
    baseArr.forEach(function (x) { byKey[keyFn(x)] = x; });
    srcArr.forEach(function (s) {
      var k = keyFn(s);
      if (k == null) return;
      if (byKey[k]) byKey[k] = Object.assign({}, byKey[k], s);
      else baseArr.push(s);
    });
    return baseArr;
  }

  function mergeModel(baseModel, src) {
    if (!src || typeof src !== 'object') return baseModel;
    var m = Object.assign({}, baseModel);
    var dims = first(src.dimensions, src.dims);
    if (Array.isArray(dims) && dims.length) {
      m.dimensions = baseModel.dimensions.map(function (d) {
        var hit = dims.filter(function (x) {
          var keys = [x.id, x.code, x.name, x.dim];
          return keys.indexOf(d.id) >= 0 || keys.indexOf(d.code) >= 0 || keys.indexOf(d.name) >= 0 || keys.indexOf(d.code && d.code.replace('D-', '')) >= 0;
        })[0];
        if (!hit) return d;
        var w = first(hit.weight_global, hit.final, hit.weight, hit.final_weight, hit.w);
        var ciLo = first(hit.ci_low, hit.lo, hit.ciLow);
        var ciHi = first(hit.ci_high, hit.hi, hit.ciHigh);
        if (hit.weight_ci95 && typeof hit.weight_ci95 === 'object') {
          ciLo = first(ciLo, hit.weight_ci95.lo);
          ciHi = first(ciHi, hit.weight_ci95.hi);
        }
        if (w && typeof w === 'object') {
          ciLo = first(ciLo, w.ci_low, w.ciLow, w.lo);
          ciHi = first(ciHi, w.ci_high, w.ciHigh, w.hi);
          w = first(w.weight, w.final, w.value, w.w);
        }
        var upd = {};
        if (w != null && !isNaN(Number(w)) && Number(w) > 0) upd.final = Number(w);
        if (ciLo != null && !isNaN(Number(ciLo))) upd.lo = Number(ciLo);
        if (ciHi != null && !isNaN(Number(ciHi))) upd.hi = Number(ciHi);
        return Object.assign({}, d, upd, { name: hit.name || d.name, role: hit.role || d.role });
      });
      // if API provides indicator weights nested in dimensions, merge them too
      var nestedInds = [];
      dims.forEach(function (xd) { (xd.indicators || []).forEach(function (i) { nestedInds.push(i); }); });
      if (nestedInds.length) m.indicators = mergeById(baseModel.indicators, nestedInds.map(function (i) {
        return Object.assign({}, i, { final: i.weight != null ? i.weight : i.final, n: i.coverage_n != null ? i.coverage_n : i.n });
      }), function (i) { return i.id || i.indicator; });
    }
    if (src.dimension_weights && typeof src.dimension_weights === 'object') {
      m.dimensions = m.dimensions.map(function (d) {
        var w = src.dimension_weights[d.id] != null ? src.dimension_weights[d.id] : src.dimension_weights[d.code];
        return w != null ? Object.assign({}, d, { final: Number(w) }) : d;
      });
    }
    var inds = first(src.indicators, src.indicator_weights);
    if (Array.isArray(inds) && inds.length) {
      m.indicators = mergeById(baseModel.indicators, inds, function (i) { return i.id || i.indicator; });
    }
    var classes = first(src.class_matrix_rows, src.classes, src.classes_list, src.class_weights_by_class);
    var cm = first(src.class_matrix, (src.weights && src.weights.class_matrix));
    if (Array.isArray(classes) && classes.length) {
      m.classes = classes.map(function (c) {
        var w = c.weights;
        if (w && typeof w === 'object' && !Array.isArray(w)) w = [w['D-A'], w['D-B'], w['D-C'], w['D-D']];
        return Object.assign({
          cls: c.cls, intent: c.intent || c.intent_family || '',
          weights: w, n_k: c.n_k, gamma: c.gamma,
          calibration: c.calibration || (['K1', 'K2'].indexOf(c.cls) >= 0 ? 'data_direction_check' : 'prior_only'),
          calibration_label: (c.calibration === 'data_direction_check' || ['K1', 'K2'].indexOf(c.cls) >= 0) ? '数据方向校准' : '先验（未校准）',
          prior_only: (c.calibration !== 'data_direction_check') && ['K1', 'K2'].indexOf(c.cls) < 0
        }, c, { weights: w });
      });
    } else if (cm && !Array.isArray(cm)) {
      var converted = [];
      Object.keys(cm).forEach(function (key) {
        var parts = String(key).split('|');
        var w = cm[key];
        if (w && typeof w === 'object' && !Array.isArray(w)) w = [w['D-A'], w['D-B'], w['D-C'], w['D-D']];
        var cls = (parts[0] || '').trim();
        converted.push({ cls: cls, intent: (parts[1] || '').trim(), weights: w, calibration: ['K1', 'K2'].indexOf(cls) >= 0 ? 'data_direction_check' : 'prior_only', calibration_label: ['K1', 'K2'].indexOf(cls) >= 0 ? '数据方向校准' : '先验（未校准）', prior_only: ['K1', 'K2'].indexOf(cls) < 0 });
      });
      if (converted.length) m.classes = converted;
    } else if (cm && Array.isArray(cm)) {
      m.classes = cm;
    }
    if (src.thresholds) m.thresholds = Object.assign({}, baseModel.thresholds, src.thresholds);
    if (Array.isArray(src.caveats) && src.caveats.length) m.caveats = src.caveats;
    if (src.validation) m.validation = Object.assign({}, baseModel.validation, src.validation);
    if (src.audit) m.audit = Object.assign({}, baseModel.audit, src.audit);
    if (src.five_scores) m.five_scores = src.five_scores;
    if (src.frozen) m.frozen = Object.assign({}, baseModel.frozen, src.frozen);
    if (src.model_version) m.model_version = src.model_version;
    if (src.skill_version) m.skill_version = src.skill_version;
    return m;
  }
  api.mergeModel = mergeModel;

  /* --------------------------------------------------------------- data loading */
  api.loadAll = function () {
    var fb = fallback();
    var out = {
      samples: fb.samples || [],
      model: fb.model || {},
      skill: fb.skill || {},
      workbench: fb.workbench || {},
      meta: fb.meta || {},
      frozen: fb.frozen_metrics || {},
      cases: fb.cases || {},
      apiCounts: { samples: 0, model: false, skill: false }
    };
    // Round4 QA：客户模式不请求内部数据接口（/api/model|samples|skill 客户侧 403），直接用内置数据
    var providerMode = true;
    try { if (window.LF && LF.mode && typeof LF.mode.isProvider === 'function') providerMode = LF.mode.isProvider(); } catch (e) { providerMode = false; }
    if (!isHttp()) return Promise.resolve(out);
    if (!providerMode) return Promise.resolve(out);

    var jobs = [];
    jobs.push(api.get('/api/model').then(function (m) {
      out.model = mergeModel(fb.model || {}, m);
      out.apiCounts.model = true;
    }).catch(function () { }));
    jobs.push(api.get('/api/samples').then(function (s) {
      var list = Array.isArray(s) ? s : first(s && s.samples, s && s.items, s && s.data, []);
      if (Array.isArray(list) && list.length) {
        var base = (fb.samples || []).slice();
        out.samples = list.map(function (row) {
          var f = base.filter(function (x) { return String(x.fid) === String(first(row.fid, row.id)); })[0] || { fid: first(row.fid, row.id), tier: 'C', I: {}, Z: {}, W: {}, content: {} };
          return mergeSample(f, row);
        });
        out.apiCounts.samples = out.samples.length;
      }
    }).catch(function () { }));
    jobs.push(api.get('/api/skill').then(function (sk) {
      if (sk && typeof sk === 'object') {
        out.skill = Object.assign({}, fb.skill || {}, sk);
        out.apiCounts.skill = true;
      }
    }).catch(function () { }));
    return Promise.all(jobs).then(function () { return out; });
  };

  /* --------------------------------------------------------------- product APIs */
  api.samples = function () {
    return api.get('/api/samples').then(function (s) {
      var list = Array.isArray(s) ? s : first(s && s.samples, s && s.items, s && s.data, []);
      return Array.isArray(list) ? list : [];
    });
  };

  api.sample = function (fid) { return api.get('/api/samples/' + encodeURIComponent(fid)); };

  /* POST /api/analyze — accepts {transcript, visual, indicators, ...} */
  api.analyze = function (payload) {
    return api.post('/api/analyze', payload, { timeout: CFG.analyzeTimeout });
  };

  /* POST /api/indicators — I1..I9 measured values → v2 DEI */
  api.indicators = function (payload) {
    return api.post('/api/indicators', payload, { timeout: CFG.analyzeTimeout });
  };

  /* POST /api/decompose — octet-stream body + ?filename= */
  api.decompose = function (file, filename) {
    var name = filename || (file && file.name) || 'upload.mp4';
    return request('/api/decompose?filename=' + encodeURIComponent(name), {
      method: 'POST', body: file, raw: true, timeout: CFG.decomposeTimeout,
      headers: { 'Content-Type': 'application/octet-stream' }
    });
  };

  /* POST /api/chat — DeepSeek tool-calling proxy; api_key only travels per-request */
  api.chat = function (messages, opts) {
    opts = opts || {};
    var settings = api.getSettings();
    var key = opts.apiKey != null ? opts.apiKey : settings.apiKey;
    var body = {
      messages: messages,
      model: opts.model || settings.model || 'deepseek-flash',
      api_key: key,
      base_url: opts.baseUrl || settings.baseUrl || 'https://api.deepseek.com'
    };
    var headers = {};
    if (key) headers['X-DeepSeek-Key'] = key;
    return api.post('/api/chat', body, { timeout: CFG.chatTimeout, headers: headers });
  };

  /* POST /api/narrate — plain-language diagnosis / rewrite draft (DeepSeek if key, template otherwise) */
  api.narrate = function (payload) {
    var settings = api.getSettings();
    var key = settings.apiKey;
    var headers = {};
    if (key) headers['X-DeepSeek-Key'] = key;
    var body = Object.assign({ model: settings.model || 'deepseek-flash', base_url: settings.baseUrl || 'https://api.deepseek.com' }, payload || {});
    return api.post('/api/narrate', body, { timeout: CFG.chatTimeout, headers: headers });
  };
  api.explain = function (payload) {
    return api.post('/api/explain', payload || {}, { timeout: CFG.timeout });
  };

  /* --------------------------------------------------------------- DeepSeek settings (localStorage only) */
  api.getSettings = function () {
    try {
      var raw = localStorage.getItem(CFG.storageKey);
      var s = raw ? JSON.parse(raw) : {};
      return {
        apiKey: s.apiKey || '',
        baseUrl: s.baseUrl || 'https://api.deepseek.com',
        model: s.model || 'deepseek-flash'
      };
    } catch (e) {
      return { apiKey: '', baseUrl: 'https://api.deepseek.com', model: 'deepseek-flash' };
    }
  };
  api.saveSettings = function (s) {
    try {
      localStorage.setItem(CFG.storageKey, JSON.stringify({
        apiKey: (s.apiKey || '').trim(),
        baseUrl: (s.baseUrl || '').trim() || 'https://api.deepseek.com',
        model: s.model || 'deepseek-flash'
      }));
      return true;
    } catch (e) { return false; }
  };
  api.clearSettings = function () {
    try { localStorage.removeItem(CFG.storageKey); } catch (e) { /* noop */ }
  };
  api.hasKey = function () { return !!api.getSettings().apiKey; };

  /* --------------------------------------------------------------- source label helpers */
  api.sourceBadge = function () {
    return state.source === 'api'
      ? { cls: 'ok', text: 'API 已连接' }
      : { cls: 'off', text: '离线数据 · 内置冻结' };
  };
  api.aiBadge = function () {
    if (state.source === 'api' && state.deepseekEnabled) return { cls: 'ok', text: 'DeepSeek 在线' };
    if (state.source === 'api') return { cls: 'warn', text: '离线助手模式' };
    return { cls: 'off', text: '离线模式' };
  };
})();
