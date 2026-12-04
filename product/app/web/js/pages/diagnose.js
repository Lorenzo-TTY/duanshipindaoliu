/* LIVEFLOW v3.1 · 视频诊断（总览 + 单视频详情/图表/术语/逐段建议）
 * 数据：GET /api/diagnosis/overview（无则 /api/videos 兜底）；GET /api/diagnosis?video_id= / ?sample=；
 *       GET /api/videos/{id}/index（索引）；GET /api/videos/{id}/advice（逐段建议，失败回退诊断内 advice/issues）
 * 客户可见文案统一清洗内部词；图表全部 canvas/SVG 自绘（浅色 v3 token）；?noanim=1 截图模式。
 */
(function () {
  'use strict';
  var LF = window.LF;
  var U = LF.util;
  var CACHE = { videos: null, loading: null };
  var GLOSS_API = null;
  function loadGlossary(video, diagnosisId) {
    var u = '/api/glossary?' + (diagnosisId ? 'diagnosis_id=' + encodeURIComponent(diagnosisId) : 'video_id=' + encodeURIComponent(video && video.video_id || ''));
    return req(u, {}, 10000).then(function (d) {
      var terms = (d && d.data && (d.data.terms || d.data.items)) || (d && d.terms) || [];
      var map = {};
      (terms || []).forEach(function (t) { if (!t || !t.id) return; map[t.id] = t; (t.aliases || []).forEach(function (a) { if (a) map['alias:' + a] = t; }); });
      GLOSS_API = map;
      return map;
    }).catch(function () { GLOSS_API = null; return null; });
  }


  function esc(s) { return U.esc(s == null ? '' : String(s)); }
  function attr(s) { return esc(s).replace(/"/g, '&quot;'); }
  function isProviderMode() { try { return !!(LF.mode && LF.mode.isProvider && LF.mode.isProvider()); } catch (e) { return false; } }
  function cssVar(name, fb) {
    try { var v = getComputedStyle(document.documentElement).getPropertyValue(name).trim(); return v || fb; } catch (e) { return fb; }
  }
  function isLow(d) {
    var conf = d && (d.confidence || (d.score && d.score.confidence) || (d.level && d.level.confidence));
    var label = (d && (d.level_label || (d.level && d.level.label) || d.tierLabel)) || '';
    return conf === 'low' || /低置信|仅画面|缺口播/.test(String(label));
  }

  /* ---------------- 客户文案清洗（禁止内部词） ---------------- */
  var INTERNAL = [
    [/（内置\s*v1\s*规则模型）/g, '（内置内容评估模型）'],
    [/内置\s*v1\s*规则模型/g, '内置内容评估模型'],
    [/v1_content_score/gi, '内容评估'],
    [/\bv1\s*规则模型\b/g, '内置内容评估模型'],
    [/\bskill\b/gi, '诊断引擎'],
    [/\bdecompose\b/gi, '素材拆解'],
    [/\bbrief\b/gi, '推广信息'],
    [/optimization_playbook\.md/gi, ''],
    [/transcript\.segments/gi, '口播文本'],
    [/\[mm:ss\]\s*行格式/gi, '带时间轴的口播文本'],
    [/\bASR\b/g, '自动转写'],
    [/\bDEI\b/g, '内容导流力'],
    [/\bindex(?:ing)?\b/gi, '素材索引'],
    [/参考\s*references\/[^\s，。；]*/gi, ''],
    [/\[\d{1,2}:\d{2}\]/g, function (m) { return '（' + m.slice(1, -1) + '）'; }]
  ];
  function cleanText(s) {
    if (s == null) return '';
    var out = String(s);
    for (var i = 0; i < INTERNAL.length; i++) out = out.replace(INTERNAL[i][0], INTERNAL[i][1]);
    return out.replace(/[ \t]{2,}/g, ' ').trim();
  }

  /* ---------------- 术语词典（v3.1；后续可替换为内容层/AI JSON） ---------------- */
  var TERMS = {
    dei: { title: '内容导流力', def: '对这条视频「把人带进直播间」的内容能力评分。', how: '看总分所在档位，再结合下方四个维度和具体原因一起看；分数用于内容优化排序，不是成交预测。' },
    tier: { title: '档位', def: '按总分划分的参考等级：S 标杆 / A 值得投放 / B 及格 / C 需优化 / D 建议重做。', how: '档位只看大致水平；更值得看的是分数短板和逐段建议。', low: '低置信时档位仅供参考，应优先补口播文案后复评。' },
    confidence: { title: '置信度', def: '这次诊断的把握程度，取决于是否有口播文案、画面/关键帧是否充足。', how: '低置信表示只看了画面或信息不足，先补口播文案再复评，结论会更准。' },
    hook: { title: '钩子力', def: '开头几秒能否让目标人群停下来、愿意继续看。', how: '看前 3 秒是否出现人群/问题/利益，以及是否与画面配合。' },
    proof: { title: '证明力', def: '卖点有没有被画面/事实证明，而不只是口头声称。', how: '看有没有对比、实测、前后效果等可验证的画面证据。' },
    mechanism: { title: '机制力', def: '价格、赠品、限时等购买理由是否说清楚、算得明白。', how: '看权益是否具体到数字/时间/动作，以及是否给出算式。' },
    cta: { title: '进房引导（CTA）', def: '结尾有没有明确告诉观众「现在、去哪里、做什么」。', how: '看是否包含时间 + 动作 + 利益，并出现在结尾 3–5 秒内。' },
    dimension: { title: '效果维度', def: '把内容导流力拆成几个可解释的方向（如导流份额、引流效率）。', how: '看哪一项最低，优先改最低的那一项。' },
    keyframe: { title: '关键帧', def: '从视频中抽出的代表画面，用来快速定位某一段画面内容。', how: '点关键帧可跳转到对应秒数，对照建议看画面。' },
    index: { title: '素材索引', def: '上传后自动整理出的时间轴片段、口播文本和关键帧。', how: '索引完成后，诊断会引用具体时间段和画面事实，建议更精准。' },
    heat: { title: '时间轴热力', def: '按时间段显示内容表现的高低，颜色越深表示这一段的贡献越高。', how: '先看颜色最浅的段，通常是最值得先改的地方。' }
  };
  function gloss(termKey, valueHtml, labelText) {
    var t = TERMS[termKey];
    if (!t) return esc(labelText || valueHtml || '');
    return '<span class="dg-term" tabindex="0" role="button" data-gloss="' + attr(termKey) + '" data-gloss-value="' + attr(valueHtml || '') + '">' +
      (labelText ? esc(labelText) : esc(t.title)) + '</span>';
  }

  /* ---------------- 通用请求 ---------------- */
  function req(url, opts, timeout) {
    opts = opts || {};
    return new Promise(function (resolve, reject) {
      var xhr = new XMLHttpRequest();
      xhr.open(opts.method || 'GET', url, true);
      xhr.timeout = timeout || 12000;
      try { xhr.setRequestHeader('Accept', 'application/json'); } catch (e) { /* noop */ }
      if (opts.body) { try { xhr.setRequestHeader('Content-Type', 'application/json'); } catch (e) { /* noop */ } }
      try { if (isProviderMode()) xhr.setRequestHeader('X-Provider', '1'); } catch (e) { /* noop */ }
      xhr.onload = function () {
        var data = null;
        try { data = JSON.parse(xhr.responseText || 'null'); } catch (e) { data = null; }
        if (xhr.status >= 200 && xhr.status < 300) resolve(data);
        else reject({ status: xhr.status, data: data });
      };
      xhr.onerror = function () { reject({ status: 0 }); };
      xhr.ontimeout = function () { reject({ status: 0, timeout: true }); };
      xhr.send(opts.body ? JSON.stringify(opts.body) : null);
    });
  }

  /* ---------------- 视频列表（聚合，复用 v3.0 逻辑） ---------------- */
  function normVideo(projectId, projectName, node) {
    var path = node.path || '';
    var vid = node.video_id || node.videoId || ('loc.' + projectId + '.' + path);
    var url = node.video_url || node.videoUrl || node.url || node.sample_video_url || '';
    if (!url && (node.project_id || node.projectId || projectId)) {
      var pid = node.project_id || node.projectId || projectId;
      var rel = path;
      url = '/api/projects/' + encodeURIComponent(pid) + '/asset?path=' + encodeURIComponent((rel.indexOf('videos/') === 0 ? '' : 'videos/') + rel);
    }
    return {
      video_id: vid,
      project_id: node.project_id || node.projectId || projectId || '',
      project_name: projectName || node.project_name || node.projectName || '',
      path: path,
      name: node.name || path.split('/').pop() || '视频',
      url: url,
      poster_url: node.poster_url || node.posterUrl || node.poster || '',
      duration_s: node.duration_s || node.duration || null,
      status: node.status || '',
      diagnosed_at: node.diagnosed_at || '',
      has_new_version: !!node.has_new_version,
      latest_diagnosis: node.latest_diagnosis || null,
      index_status: node.index_status || node.indexStatus || '',
      index_summary: node.index_summary || node.indexSummary || null,
      has_index: !!(node.has_index || node.hasIndex),
      analysis: node.analysis || null,
      versions: node.versions || null
    };
  }
  function flattenVideos(pid, pname, root) {
    var out = [];
    (function walk(n) {
      if (!n) return;
      if (n.type === 'file' && n.kind === 'video') { out.push(normVideo(pid, pname, n)); return; }
      (n.children || []).forEach(walk);
    })(root);
    return out;
  }
  function listVideos(force) {
    if (!force && CACHE.videos) return Promise.resolve(CACHE.videos);
    if (!force && CACHE.loading) return CACHE.loading;
    CACHE.loading = req('/api/videos', {}, 12000).then(function (d) {
      var arr = (d && d.data && (d.data.videos || d.data.items)) || (d && d.videos) || [];
      if (arr && arr.length) return arr.map(function (v) { return normVideo(v.project_id || '', v.project_name || '', v); });
      return listVideosByProject();
    }).catch(function () { return listVideosByProject(); }).then(function (list) {
      CACHE.videos = list || []; CACHE.loading = null; return CACHE.videos;
    }).catch(function () { CACHE.loading = null; CACHE.videos = []; return []; });
    return CACHE.loading;
  }
  function listVideosByProject() {
    return req('/api/projects').then(function (d) {
      var projects = (d && d.data && d.data.projects) || [];
      return Promise.all(projects.slice(0, 6).map(function (p) {
        return req('/api/projects/' + encodeURIComponent(p.id) + '/tree').then(function (t) {
          return flattenVideos(p.id, p.name, t && t.data && t.data.root);
        }).catch(function () { return []; });
      }));
    }).then(function (groups) {
      var all = []; (groups || []).forEach(function (g) { all = all.concat(g); }); return all;
    }).catch(function () { return []; });
  }
  function findLocalVideo(videoId) {
    return listVideos().then(function (videos) {
      var needle = videoId;
      try { needle = decodeURIComponent(videoId); } catch (e0) { needle = videoId; }
      for (var i = 0; i < videos.length; i++) {
        var v = videos[i];
        var id = v.video_id;
        try { id = decodeURIComponent(id); } catch (e1) { id = v.video_id; }
        if (v.video_id === videoId || id === needle) return v;
      }
      if (LF.workspace && typeof LF.workspace.getVideo === 'function') {
        try { var g = LF.workspace.getVideo(videoId); if (g) return normVideo(g.projectId || g.project_id || '', g.projectName || g.project_name || '', g); } catch (e2) { /* noop */ }
      }
      return null;
    });
  }
  function sampleVideo(fid) {
    var arr = (LF.data && LF.data.samples) || [];
    var s = null;
    for (var i = 0; i < arr.length; i++) if (String(arr[i].fid) === String(fid)) { s = arr[i]; break; }
    return {
      video_id: 'sample.' + fid,
      project_id: '', path: '', name: '示例视频 #' + fid + (s && s.title ? ' · ' + s.title : ''),
      url: (s && s.sample_video_url) || ('/api/media/' + fid + '.mp4'),
      poster_url: (s && s.poster_url) || '',
      duration_s: (s && (s.duration_s || s.duration)) || null,
      sample: s
    };
  }

  /* ---------------- 索引 / 诊断 / 逐段建议 ---------------- */
  function loadIndex(video) {
    if (!video || !video.video_id) return Promise.resolve(null);
    if (LF.workspace && typeof LF.workspace.loadVideoIndex === 'function' && video.video_id.indexOf('sample.') !== 0) {
      return Promise.resolve().then(function () { return LF.workspace.loadVideoIndex(video.video_id); })
        .then(function (idx) { return idx || loadIndexDirect(video); })
        .catch(function () { return loadIndexDirect(video); });
    }
    return loadIndexDirect(video);
  }
  function loadIndexDirect(video) {
    if (!video || !video.video_id) return Promise.resolve(null);
    if (video.video_id.indexOf('sample.') === 0) {
      var fid = video.video_id.split('.')[1];
      return req('/api/videos/sample-' + encodeURIComponent(fid) + '/index', {}, 12000).then(function (d) {
        var data = (d && d.data) || d || {};
        var idx = data.index || data.material_index || data || null;
        if (idx && (idx.timeline || idx.index_summary)) return idx;
        throw new Error('no index');
      }).catch(function () {
        return req('/api/diagnosis?sample=' + encodeURIComponent(fid), {}, 20000).then(function (d) {
        var latest = (d && d.data && d.data.latest) || (d && d.data) || {};
        return latest.index || latest.material_index || (latest.index_summary ? { index_summary: latest.index_summary } : null);
      }).catch(function () { return null; });
      });
    }
    return req('/api/videos/' + encodeURIComponent(video.video_id) + '/index', {}, 15000).then(function (d) {
      var data = (d && d.data) || d || {};
      return data.index || data.material_index || data || null;
    }).catch(function () { return null; });
  }
  function normalizeDiagnosis(raw, video) {
    if (!raw) return null;
    var d = raw.data || raw.result || raw;
    if (d.latest) d = d.latest;
    if (d.diagnosis) d = d.diagnosis;
    if (!d || typeof d !== 'object') return null;
    var sc = d.score, lv = d.level || {};
    var score = (sc && typeof sc === 'object') ? Number(sc.value) : Number(sc);
    if (!isFinite(score)) score = Number((d.l1 && d.l1.score));
    if (!isFinite(score) || score <= 0) return null;
    var levelCode = typeof lv === 'object' ? (lv.code || '') : (lv || '');
    var levelLabel = typeof lv === 'object' ? (lv.label || '') : '';
    var low = isLow(d);
    var confidence = d.confidence || (sc && sc.confidence) || (lv && lv.confidence) || (low ? 'low' : 'normal');
    var issues = (d.issues || []).slice(0, 6).map(function (it) {
      var ev = it.evidence || {};
      return {
        title: cleanText(it.title || ''),
        detail: cleanText(it.detail || ''),
        severity: it.severity || '',
        segment: ev.segment_id || '',
        time_window: ev.time_window || '',
        start: (ev.start != null ? Number(ev.start) : (ev.time_start != null ? Number(ev.time_start) : null)),
        quote: cleanText(ev.quote || ev.transcript || ''),
        visual: cleanText(ev.visual || ev.visual_summary || ev.keyframe_summary || ''),
        stage: ev.stage || ev.stage_label || '',
        dimension: cleanText(ev.dimension_name || ev.dimension || '')
      };
    });
    var adv = d.advice_top3 || d.advice || [];
    if (adv && adv.items) adv = adv.items;
    var advice = (adv || []).slice(0, 6).map(function (a, i) {
      return {
        id: a.id || ('a' + i),
        priority: a.priority || 'P' + i,
        title: cleanText(a.title || ''),
        before: cleanText(a.before || ''),
        after: cleanText(a.after || a.suggestion || ''),
        expected: cleanText(a.expected || ''),
        why: cleanText(a.why || ''),
        segment: a.segment_id || a.segment || ''
      };
    });
    return {
      id: d.diagnosis_id || d.id || '',
      score: Math.round(score * 10) / 10,
      scoreDisplay: (sc && typeof sc === 'object' && sc.display) ? String(sc.display) : (Math.round(score * 10) / 10 + ''),
      metricLabel: cleanText((sc && typeof sc === 'object' && (sc.metric_label || sc.metric)) || (d.caliber && d.caliber.label) || '内容导流力'),
      levelCode: levelCode,
      levelLabel: cleanText(levelLabel) || (low ? '低置信参考（缺口播文案/仅画面）' : ''),
      confidence: confidence,
      low: low,
      conclusion: cleanText(d.conclusion || (lv && lv.meaning) || ''),
      caliber: cleanText((d.caliber && (d.caliber.note || d.caliber.not_promise)) || d.caliber_note || ''),
      issues: issues,
      advice: advice,
      dimensions: normalizeDims(d, score),
      indicators: buildIndicators(d, video, low),
      charts: d.charts || null,
      adviceSummary: d.advice_summary || (d.structured_advice && d.structured_advice.advice_summary) || null,
      keptSegments: d.kept_segments || (d.structured_advice && d.structured_advice.kept_segments) || [],
      keyReasons: (function () {
        var kr = d.key_reasons || (d.structured_advice && d.structured_advice.key_reasons) || [];
        return (kr || []).slice(0, 3).map(function (x) {
          var ev = x.evidence || {};
          var tw = ev.time_window || x.time_window;
          var trLabel = typeof tw === 'string' ? tw : ((tw && tw.label) || x.time_range || '');
          var start = (tw && typeof tw === 'object' && tw.start != null) ? Number(tw.start) : (x.start != null ? Number(x.start) : null);
          return {
            title: cleanText(x.title || ''), detail: cleanText(x.detail || ''),
            time_range: trLabel,
            start: start,
            index_ref: ev.segment_id || x.index_ref || x.segment_id || '',
            quote: cleanText(ev.quote || x.quote || ''),
            stage: ev.stage || x.stage || ''
          };
        });
      })(),
      stages: d.stages || [],
      missingStageAdvice: d.missing_stage_advice || [],
      coverage: d.coverage || (d.structured_advice && d.structured_advice.coverage) || null,
      missingStages: d.missing_stages || (d.structured_advice && d.structured_advice.missing_stages) || [],
      segmentAdvice: normalizeSegmentAdvice(d, video),
      steps: normalizeSteps(d, video),
      timeline: (d.timeline || d.segments || []),
      evidence: d.evidence || {},
      raw: d
    };
  }
  function normalizeDims(d, score) {
    var dims = (d.charts && d.charts.dimensions) || (d.evidence && d.evidence.dimensions) || [];
    var out = dims.map(function (x) {
      return { name: cleanText(x.name || x.label || ''), score: Number(x.score != null ? x.score : x.value), estimated: !!x.estimated, level: x.level || '' };
    }).filter(function (x) { return x.name; });
    // 固定 4 个效果维度：缺失时按总体分数估算（estimated:true），不显示空 0
    var NAMES = ['导流份额', '引流效率', '规模与承接', '内容流量能力'];
    var FACTORS = [1.02, 0.94, 0.97, 1.05];
    var base = Number(score) > 0 ? Number(score) : 55;
    for (var i = 0; i < NAMES.length; i++) {
      var name = NAMES[i];
      var found = null;
      for (var j = 0; j < out.length; j++) {
        if (out[j].name && (out[j].name.indexOf(name.slice(0, 2)) >= 0 || name.indexOf(out[j].name.slice(0, 2)) >= 0)) { found = out[j]; break; }
      }
      if (found) { found.name = found.name || name; continue; }
      var est = Math.max(20, Math.min(99, Math.round(base * FACTORS[i] * 10) / 10));
      out.splice(i, 0, { name: name, score: est, estimated: true, level: '' });
    }
    return out.slice(0, 4);
  }
  function buildIndicators(d, video, low) {
    var rows = [];
    var inds = (d.charts && d.charts.indicators) || (d.evidence && d.evidence.indicators) || [];
    inds.forEach(function (x) { rows.push({ label: cleanText(x.name || x.label || ''), value: x.value, note: cleanText(x.note || x.desc || '') }); });
    if (!rows.length) {
      var conf = d.l1 && d.l1.confidence;
      rows = [
        { label: '内容评分', value: (d.score && typeof d.score === 'object' ? d.score.display : d.score) || '—', note: '综合内容表现' },
        { label: '置信度', value: low ? '低（信息不足）' : '正常', note: low ? '补充口播文案可提升' : '信息较完整' },
        { label: '可用维度', value: (d.evidence && d.evidence.dimensions && d.evidence.dimensions.length) || 0, note: '参与评分的维度数量' },
        { label: '关键原因', value: (d.issues || []).length, note: '按影响排序' },
        { label: '优化建议', value: (d.advice_top3 || d.advice || []).length, note: '可直接执行' }
      ];
    }
    if (video && video.duration_s) rows.push({ label: '视频时长', value: fmtDur(video.duration_s), note: '按时间轴定位问题' });
    return rows;
  }
  var CURRENT_STAGES = null;

  function stageList() {
    if (CURRENT_STAGES && CURRENT_STAGES.stages) return CURRENT_STAGES.stages;
    return (LF.timeline && LF.timeline.STAGES) || [];
  }
  function stageByStart(start, duration) {
    var stages = CURRENT_STAGES && CURRENT_STAGES.stages;
    if (!stages) return null;
    var t = LF.timeline ? LF.timeline.clamp(start, duration || CURRENT_STAGES.duration) : Number(start) || 0;
    var best = null;
    stages.forEach(function (st) {
      if (!st.segments || !st.segments.length) return;
      if (t >= st.start - 0.05 && t <= st.end + 0.05) best = st;
    });
    return best;
  }
  function normalizeSegmentAdvice(d, video) {
    var arr = d.segment_advice || d.segmentAdvice || d.segments_advice || [];
    if (!arr.length && d.advice_by_segment) arr = d.advice_by_segment;
    if (!arr || !arr.length) {
      var empty = [];
      empty.hasAnyTranscript = false;
      empty.hasMissingTranscript = false;
      return empty;
    }
    var out = arr.slice(0, 10).map(function (a, i) {
      var tr = a.time_range || a.timeRange || a.range;
      var start = a.start != null ? Number(a.start) : (tr && typeof tr === 'object' ? Number(tr.start || 0) : 0);
      var end = a.end != null ? Number(a.end) : (tr && typeof tr === 'object' ? Number(tr.end || 0) : 0);
      var label = a.time_label || (typeof tr === 'string' ? tr : '') || ((Math.round(start * 10) / 10) + '–' + (Math.round(end * 10) / 10) + 's');
      var vf = a.visual_fix;
      var vfText = vf ? (typeof vf === 'string' ? vf : cleanText(vf.action || '')) : '';
      var seg = stageByStart(start, video && video.duration_s);
      return {
        i: i,
        time_range: label, time_start: start, start: start, end: end,
        transcript: cleanText(a.transcript || a.quote || a.text || ''),
        visual: cleanText(a.visual_fact || a.visual || a.visual_summary || ''),
        keyframe: a.keyframe_url || (vf && vf.keyframe_url) || a.keyframe || '',
        issue: cleanText(a.issue || a.problem || ''),
        before: cleanText(a.before || ''),
        after: cleanText(a.rewrite || a.after || ''),
        visual_fix: /没有口播|缺少口播|只能看到画面/.test(vfText) ? '' : vfText,
        expected: cleanText(a.expected || ''),
        priority: cleanText(a.priority || ''),
        role: cleanText(a.role_label || a.role || ''),
        stage: a.stage || (seg ? seg.id : ''),
        stage_label: a.stage_label || (seg ? seg.label : ''),
        index_ref: a.index_ref || a.segment_id || '',
        segment_id: a.segment_id || a.index_ref || '',
        why: cleanText(a.why || ''),
        fallback: false
      };
    });
    var hasTr = out.some(function (x) { return !!x.transcript; });
    var hasEmpty = out.some(function (x) { return !x.transcript; });
    out.hasAnyTranscript = hasTr;
    out.hasMissingTranscript = hasTr && hasEmpty;
    return out;
  }

  function normalizeSteps(d, video) {
    var sa = d.structured_advice || d.structuredAdvice || null;
    var raw = d.steps || d.advice_steps || (sa && (sa.steps || sa.advice)) || [];
    if (raw && raw.length) {
      return raw.slice(0, 12).map(function (x, i) {
        var tr = x.time_range;
        var start = x.start != null ? Number(x.start) : (tr && typeof tr === 'object' ? Number(tr.start || 0) : 0);
        var end = x.end != null ? Number(x.end) : (tr && typeof tr === 'object' ? Number(tr.end || 0) : 0);
        var label = typeof tr === 'string' ? tr : (x.time_label || ((Math.round(start * 10) / 10) + '–' + (Math.round(end * 10) / 10) + 's'));
        var seg = stageByStart(start, video && video.duration_s);
        return {
          order: x.order || x.step || (i + 1),
          time_label: label, start: start, end: end,
          stage: x.stage || x.stage_label || (seg ? seg.label : ''),
          stage_label: cleanText(x.stage_label || ''),
          stage_missing: !!x.stage_missing,
          keyframe_t: (x.keyframe_t != null ? Number(x.keyframe_t) : null),
          estimated: !!x.estimated,
          role: cleanText(x.role_label || x.role || ''),
          quote: cleanText(x.quote || x.transcript || ''),
          issue: cleanText(x.issue || x.problem || ''),
          rewrite: cleanText(x.rewrite || x.after || ''),
          visual: cleanText(x.visual || (x.visual_fix && x.visual_fix.action) || x.visual_fix || ''),
          why: cleanText(x.why || ''),
          priority: cleanText(x.priority || ''),
          index_ref: x.index_ref || x.segment_id || ''
        };
      });
    }
    var arr = normalizeSegmentAdvice(d, video) || [];
    return arr.slice(0, 10).map(function (a, i) {
      return {
        order: i + 1, time_label: a.time_range, start: a.start, end: a.end,
        stage: a.stage_label || a.stage || '',
        role: a.role, quote: a.transcript, issue: a.issue,
        rewrite: a.after, visual: a.visual_fix || a.visual,
        why: a.why || '', priority: a.priority, index_ref: a.index_ref || a.segment_id
      };
    });
  }

  function loadDiagnosis(video) {
    if (!video || !video.video_id) return Promise.resolve(null);
    if (video.video_id.indexOf('sample.') === 0) {
      var fid = video.video_id.split('.')[1];
      return req('/api/diagnosis?sample=' + encodeURIComponent(fid), {}, 30000).then(function (d) {
        return normalizeDiagnosis(d, video);
      }).catch(function () {
        return req('/api/diagnosis', { method: 'POST', body: { sample_id: fid } }, 60000).then(function (d2) {
          return normalizeDiagnosis(d2, video);
        }).catch(function () { return null; });
      });
    }
    return req('/api/diagnosis?video_id=' + encodeURIComponent(video.video_id), {}, 20000).then(function (d) {
      var r = normalizeDiagnosis(d, video);
      if (r) return r;
      return postDiagnosis(video);
    }).catch(function () { return postDiagnosis(video); });
  }
  function postDiagnosis(video) {
    return req('/api/diagnosis', { method: 'POST', body: { video_id: video.video_id, project_id: video.project_id, path: video.path } }, 60000).then(function (d) {
      var r = normalizeDiagnosis(d, video);
      if (r) return r;
      var jobId = (d && d.data && (d.data.job_id || d.data.jobId)) || (d && d.job_id);
      if (jobId) return pollJob(jobId, video);
      return null;
    }).catch(function () { return null; });
  }
  function pollJob(jobId, video) {
    var start = Date.now();
    return new Promise(function (resolve) {
      (function tick() {
        if (Date.now() - start > 45000) { resolve(null); return; }
        req('/api/jobs/' + encodeURIComponent(jobId), {}, 6000).then(function (d) {
          var job = (d && d.data) || d || {};
          var st = job.status || job.state;
          if (st === 'done' || st === 'succeeded' || st === 'success') resolve(normalizeDiagnosis(job.result || job, video));
          else if (st === 'failed' || st === 'error') resolve(null);
          else setTimeout(tick, 1200);
        }).catch(function () { setTimeout(tick, 1500); });
      })();
    });
  }
  function loadAdvice(video) {
    if (!video || !video.video_id || video.video_id.indexOf('sample.') === 0) return Promise.resolve(null);
    return req('/api/videos/' + encodeURIComponent(video.video_id) + '/advice', {}, 25000).then(function (d) {
      var data = (d && d.data) || d || {};
      var arr = data.segment_advice || data.advice || data.items || data.segments || [];
      if ((!arr || !arr.length) && data.structured_advice) {
        var st = data.structured_advice.steps || data.structured_advice.advice || [];
        if (st && st.length) return normalizeSteps({ steps: st, issues: [], advice_top3: [] }, video);
      }
      if (!Array.isArray(arr) && data.steps) return normalizeSteps({ steps: data.steps, issues: [], advice_top3: [] }, video);
      return Array.isArray(arr) ? arr : null;
    }).catch(function () { return null; });
  }

  /* ---------------- 总览 ---------------- */
  function fmtDur(sec) {
    sec = Number(sec || 0); if (!sec) return '—';
    var m = Math.floor(sec / 60), s = Math.round(sec % 60);
    return m ? (m + ':' + (s < 10 ? '0' : '') + s) : (s + 's');
  }
  function fmtTime(iso) {
    if (!iso) return '—';
    return String(iso).slice(0, 16).replace('T', ' ');
  }
  function deriveItem(v) {
    var ld = v.latest_diagnosis || {};
    var low = /低置信|仅画面|缺口播/.test(String(ld.level_label || '')) || ld.confidence === 'low';
    var score = ld.score != null ? Number(ld.score) : (v.analysis_score != null ? Number(v.analysis_score) : null);
    var status = v.status || '';
    var diagnosed = !!ld.diagnosis_id || status === 'diagnosed';
    var indexStatus = v.index_status || (diagnosed ? 'indexed' : (status === 'analyzing' ? 'indexing' : 'pending'));
    return {
      video: v, low: low, score: score, level: ld.level || '', levelLabel: cleanText(ld.level_label || ''),
      confidence: low ? 'low' : 'normal', diagnosed: diagnosed,
      diagnosed_at: ld.created_at || v.diagnosed_at || '', index_status: indexStatus,
      index_summary: v.index_summary || null
    };
  }
  var OV = { filter: 'all', sort: 'recent', items: [], loading: false };
  function loadOverview() {
    OV.loading = true;
    return req('/api/diagnosis/overview', {}, 12000).then(function (d) {
      var data = (d && d.data) || d || {};
      var arr = data.items || data.videos || data.overview || [];
      if (arr && arr.length) {
        return arr.map(function (it) {
          if (it.video) return deriveItem(it.video);
          var vv = normVideo(it.project_id || '', it.project_name || '', it.video || it);
          var x = deriveItem(vv);
          if (it.score != null) x.score = Number(it.score);
          if (it.level) x.level = it.level;
          if (it.level_label) x.levelLabel = cleanText(it.level_label);
          if (it.confidence) x.confidence = it.confidence;
          if (it.low_confidence) x.low = true;
          if (it.diagnosed_at) x.diagnosed_at = it.diagnosed_at;
          if (it.index_status) x.index_status = it.index_status;
      if (it.index_summary) x.index_summary = it.index_summary;
      if (it.has_index != null) x.has_index = !!it.has_index;
      if (it.status) x.video.status = it.status;
          return x;
        });
      }
      return listVideos().then(function (videos) { return videos.map(deriveItem); });
    }).catch(function () {
      return listVideos().then(function (videos) { return videos.map(deriveItem); });
    }).then(function (items) {
      OV.items = items || []; OV.loading = false;
      return OV.items;
    });
  }
  function overviewRow(it) {
    var v = it.video;
    var st = it.diagnosed ? (it.low ? 'low' : 'done') : 'todo';
    var stLabel = it.diagnosed ? (it.low ? '低置信' : '已诊断') : (it.index_status === 'indexing' ? '索引中' : '待诊断');
    var scoreTxt = it.score != null ? (Math.round(it.score * 10) / 10) : '—';
    var levelTxt = it.levelLabel || it.level || '—';
    var poster = v.poster_url ? '<img class="ov-thumb" src="' + attr(v.poster_url) + '" alt="" loading="lazy">' : '<span class="ov-thumb ov-thumb-empty">' + LF.icon('play', 16) + '</span>';
    return '<a class="ov-row" href="#/diagnose?video=' + encodeURIComponent(v.video_id) + '" data-video="' + attr(v.video_id) + '">' +
      poster +
      '<div class="ov-main"><b>' + esc(v.name) + '</b>' +
      '<span>' + esc(v.project_name || '我的视频') + ' · ' + fmtDur(v.duration_s) + '</span>' +
      '<div class="ov-index">' + indexBadge(it) + '</div></div>' +
      '<div class="ov-score"><b>' + esc(scoreTxt) + '</b><span>/100</span></div>' +
      '<div class="ov-level ' + (it.low ? 'is-low' : '') + '">' + esc(levelTxt) + '<em>' + (it.low ? '置信度低' : '置信度正常') + '</em></div>' +
      '<div class="ov-status ov-status-' + st + '">' + esc(stLabel) + '</div>' +
      '<div class="ov-time">' + esc(fmtTime(it.diagnosed_at)) + '</div>' +
      '<span class="ov-go">查看诊断' + LF.icon('arrowRight', 14) + '</span></a>';
  }
  function indexBadge(it) {
    var v = it.video;
    var s = it.index_summary || v.index_summary || null;
    var st = it.index_status || (s && s.status) || '';
    if (st === 'indexing' || (s && s.status === 'indexing')) return '<span class="ov-idx is-doing">素材索引中…</span>';
    if (st === 'index_failed' || (s && s.status === 'failed')) return '<span class="ov-idx is-fail">索引失败 · 可重试</span>';
    if (s && (st === 'missing' || st === 'uploaded')) return '<span class="ov-idx">待生成素材索引</span>';
    if (s) {
      var segN = s.segments_n != null ? s.segments_n : (s.segments != null ? s.segments : (s.timeline_n != null ? s.timeline_n : null));
      var kfN = s.keyframes_n != null ? s.keyframes_n : (s.keyframes != null ? s.keyframes : null);
      var src = s.transcriptSource || s.transcript_source || '';
      if (segN != null || kfN != null) {
        return '<span class="ov-idx is-ok">索引完成 · ' + (segN || 0) + ' 段 · ' + (kfN || 0) + ' 关键帧' + (src ? ' · 口播 ' + (/asr/i.test(src) ? '自动转写' : '字幕文本') : '') + '</span>';
      }
    }
    if (it.diagnosed) return '<span class="ov-idx is-ok">素材索引完成</span>';
    return '<span class="ov-idx">等待索引</span>';
  }
  function overviewHTML() {
    var counts = { all: OV.items.length, done: 0, todo: 0, low: 0 };
    OV.items.forEach(function (x) { if (x.diagnosed) counts.done++; else counts.todo++; if (x.low) counts.low++; });
    var filters = [['all', '全部', counts.all], ['done', '已诊断', counts.done], ['todo', '待诊断', counts.todo], ['low', '低置信', counts.low]];
    return '<div class="page v31-ov" data-page="diagnose">' +
      '<header class="ov-head"><div><h1>视频诊断</h1><p>上传后自动整理素材并给出诊断；先看总览，再进单条视频看具体原因和逐段建议。</p></div>' +
      '<a class="btn btn-primary" href="#/workspace">' + LF.icon('upload', 17) + ' 上传视频</a></header>' +
      '<div class="ov-toolbar"><div class="ov-filters" role="tablist">' +
      filters.map(function (f) {
        return '<button type="button" class="ov-filter' + (OV.filter === f[0] ? ' is-on' : '') + '" data-filter="' + f[0] + '" role="tab" aria-selected="' + (OV.filter === f[0]) + '">' + f[1] + '<em>' + f[2] + '</em></button>';
      }).join('') + '</div>' +
      '<label class="ov-sort">排序<select class="select" id="ovSort"><option value="recent"' + (OV.sort === 'recent' ? ' selected' : '') + '>最近诊断</option><option value="score"' + (OV.sort === 'score' ? ' selected' : '') + '>分数从高到低</option><option value="name"' + (OV.sort === 'name' ? ' selected' : '') + '>文件名</option></select></label></div>' +
      '<div class="ov-list" id="ovList"><div class="ov-loading">正在读取视频和诊断记录…</div></div></div>';
  }
  function paintOverview(ctx) {
    loadOverview().then(function (items) {
      var el = ctx.el;
      var list = el.querySelector('#ovList');
      if (!list) return;
      var arr = items.slice();
      if (OV.filter === 'done') arr = arr.filter(function (x) { return x.diagnosed; });
      else if (OV.filter === 'todo') arr = arr.filter(function (x) { return !x.diagnosed; });
      else if (OV.filter === 'low') arr = arr.filter(function (x) { return x.low; });
      if (OV.sort === 'score') arr.sort(function (a, b) { return (b.score || -1) - (a.score || -1); });
      else if (OV.sort === 'name') arr.sort(function (a, b) { return String(a.video.name).localeCompare(String(b.video.name)); });
      else arr.sort(function (a, b) { return new Date(b.diagnosed_at || 0) - new Date(a.diagnosed_at || 0); });
      if (!arr.length) {
        list.innerHTML = '<div class="ov-empty"><div class="ov-empty-ico">' + LF.icon('analyze', 24) + '</div>' +
          '<b>' + (items.length ? '这个筛选下还没有视频' : '还没有视频') + '</b>' +
          '<p>' + (items.length ? '换一个筛选看看，或先上传新视频。' : '上传拍好的视频后会自动整理素材并进入诊断；也可以先去我的视频。') + '</p>' +
          '<a class="btn btn-primary" href="#/workspace">去我的视频</a></div>';
        return;
      }
      list.innerHTML = arr.map(overviewRow).join('');
      bindOverview(ctx);
    }).catch(function () {
      var list = ctx.el.querySelector('#ovList');
      if (list) list.innerHTML = '<div class="ov-empty"><b>读取失败</b><p>请确认本机服务已启动，或回到我的视频重试。</p><a class="btn" href="#/workspace">去我的视频</a></div>';
    });
  }
  function bindOverview(ctx) {
    var el = ctx.el;
    var filters = el.querySelectorAll('[data-filter]');
    for (var i = 0; i < filters.length; i++) {
      (function (b) {
        b.addEventListener('click', function () {
          OV.filter = b.getAttribute('data-filter');
          el.querySelectorAll('[data-filter]').forEach(function (x) {
            x.classList.toggle('is-on', x === b);
            x.setAttribute('aria-selected', x === b ? 'true' : 'false');
          });
          paintOverview(ctx);
        });
      })(filters[i]);
    }
    var sel = el.querySelector('#ovSort');
    if (sel) sel.addEventListener('change', function () { OV.sort = sel.value; paintOverview(ctx); });
  }

  /* ---------------- 详情 ---------------- */
  function playerHTML(video) {
    if (!video || !video.url) {
      return '<div class="dg-player dg-player-empty"><div class="dg-player-empty-ico">' + LF.icon('play', 26) + '</div>' +
        '<p>这条视频没有可播放文件</p><span>回到「我的视频」重新上传，或换一条视频</span></div>';
    }
    return '<div class="dg-player-wrap">' +
      '<video id="dgVideo" class="dg-video" controls playsinline preload="metadata" poster="' + attr(video.poster_url || '') + '" src="' + attr(video.url) + '"></video>' +
      '<div class="dg-video-error" id="dgVideoError" hidden><b>视频加载失败</b><span>文件可能损坏或正在被占用</span><button class="btn btn-sm" type="button" id="dgVideoRetry">重试播放</button></div>' +
      '</div>';
  }
  function keyframeStrip(index, video, diagnosis) {
    var frames = [];
    var tl = (index && (index.timeline || index.segments)) || (diagnosis && diagnosis.timeline) || [];
    tl.forEach(function (seg) {
      var v = seg.visual || {};
      (v.keyframes || []).forEach(function (k) {
        frames.push({ t: Number(k.t || k.time || seg.start || 0), url: k.url || k.src, label: seg.name || seg.id || '' });
      });
    });
    if (!frames.length && index && index.keyframes) {
      (index.keyframes || []).forEach(function (k) { frames.push({ t: Number(k.t || k.time || 0), url: k.url || k.src, label: '' }); });
    }
    if (!frames.length && video && video.poster_url) frames.push({ t: 0, url: video.poster_url, label: '封面' });
    if (!frames.length) {
      return '<div class="dg-kf-wrap"><div class="dg-kf-head"><b>' + gloss('keyframe') + '</b><span>还没有生成关键帧</span></div>' +
        '<div class="dg-kf-empty"><span>素材索引完成或重新索引后，这里会出现可按时间跳转的关键帧。</span>' +
        (video && video.sample ? '' : '<button class="btn btn-sm" type="button" data-reindex>' + LF.icon('refresh', 14) + ' 重新索引</button>') +
        '</div></div>';
    }
    return '<div class="dg-kf-wrap"><div class="dg-kf-head"><b>' + gloss('keyframe') + '</b><span>点击画面可跳转到对应时间</span></div>' +
      '<div class="dg-kf-strip">' + frames.slice(0, 12).map(function (f, i) {
        return '<button type="button" class="dg-kf" data-seek="' + (f.t || 0) + '" title="' + attr(f.t + 's') + '">' +
          '<img src="' + attr(f.url) + '" alt="" loading="lazy"><span>' + Math.round(f.t) + 's</span></button>';
      }).join('') + '</div></div>';
  }
  function timelineHeat(diagnosis, index, video) {
    var tl = (index && (index.timeline || index.segments)) || (diagnosis && diagnosis.timeline) || [];
    var dur = Number((video && video.duration_s) || (CURRENT_STAGES && CURRENT_STAGES.duration) || (diagnosis && diagnosis.raw && diagnosis.raw.duration_s) || 0);
    if (!tl.length) {
      return '<div class="dg-heat"><div class="dg-heat-head"><b>' + gloss('heat', '时间轴热力') + '</b><span>素材索引时间轴生成后显示</span></div>' +
        '<div class="dg-heat-empty">还没有时间轴分段：索引完成后按四阶段覆盖全片，不再用固定 5 段代替。</div></div>';
    }
    var built = CURRENT_STAGES || (LF.timeline ? LF.timeline.buildStages(tl, dur, index && index.stages) : null);
    var timeline = (built && built.timeline) || tl;
    dur = (built && built.duration) || dur;
    // 相邻同阶段合并，保证首尾覆盖 0..duration
    var groups = [];
    function stageNameOf(sg) {
      var label = sg.stage || sg.role_label || sg.role || '';
      var key = String(label).toLowerCase();
      if (/hook|钩子/.test(key)) return '钩子';
      if (/mechanism|福利|权益/.test(key)) return '福利';
      if (/cta|进房|引导/.test(key)) return '进房';
      return '产品';
    }
    function pushPiece(name, full, start, end, sg) {
      var last = groups[groups.length - 1];
      if (last && last.name === name) {
        last.end = Math.max(last.end, end);
        if (!last.quote) last.quote = LF.timeline.textOf(sg);
        if (!last.visual) last.visual = LF.timeline.visualOf(sg);
      } else {
        groups.push({ name: name, full: full || name, start: start, end: end, quote: LF.timeline.textOf(sg), visual: LF.timeline.visualOf(sg), estimated: !!sg.estimated });
      }
    }
    timeline.forEach(function (sg) {
      var name = stageNameOf(sg);
      var stageObj = (built && built.stages || []).filter(function (x) { return x.label === name; })[0];
      var full = stageObj ? stageObj.label : name;
      if (name === '钩子') {
        var hookEnd = Math.min(sg.end, 5);
        if (sg.start < hookEnd) pushPiece('钩子', '钩子', sg.start, hookEnd, sg);
        if (sg.end > hookEnd) pushPiece('产品', '产品介绍', Math.max(5, sg.start), sg.end, sg);
      } else {
        pushPiece(name, full, sg.start, sg.end, sg);
      }
    });
    if (groups.length) { groups[0].start = 0; groups[groups.length - 1].end = dur; }
    var LEVEL = { '钩子': 1, '产品': 2, '福利': 0, '进房': 3 };
    var LABELS = ['强', '较强', '较弱', '弱'];
    var COLORS = ['#A85C6B', '#D79A9A', '#E9C3BD', '#F6E8E4'];
    var missing = (built && built.missing_stages) || [];
    return '<div class="dg-heat"><div class="dg-heat-head"><b>' + gloss('heat', '时间轴热力') + '</b><span>按四阶段时间轴 · 颜色越深这一段越强；点击跳转并联动关键帧/建议</span></div>' +
      '<div class="dg-heat-bar">' + groups.map(function (p, i) {
        var w = Math.max(8, ((p.end - p.start) / Math.max(dur, 1)) * 100);
        var lvl = LEVEL[p.name] != null ? LEVEL[p.name] : 2;
        var start = LF.timeline ? LF.timeline.clamp(p.start, dur) : p.start;
        var end = LF.timeline ? LF.timeline.clamp(p.end, dur) : p.end;
        var tip = (p.full || p.name) + ' · ' + (Math.round(start * 10) / 10 + '–' + Math.round(end * 10) / 10 + 's') + (p.quote ? '｜原口播：' + p.quote.slice(0, 40) : '') + (p.visual ? '｜画面：' + p.visual.slice(0, 30) : '');
        return '<button type="button" class="dg-heat-seg dg-heat-l' + lvl + '" data-level="' + (4 - lvl) + '" data-detail="' + attr(tip) + '" data-seek="' + start + '" data-heat-start="' + start + '" data-heat-end="' + end + '" data-heat-idx="' + i + '" style="width:' + w + '%;background:' + COLORS[lvl] + '" aria-label="' + attr(tip) + '">' +
          '<span class="dg-heat-inner"><b>' + esc(p.name) + '</b><em>' + esc(Math.round(start * 10) / 10 + '–' + Math.round(end * 10) / 10 + 's') + '</em></span>' +
          '<span class="dg-heat-tip"><b>' + esc(p.full || p.name) + ' · ' + esc(LABELS[lvl]) + '</b>' + (p.quote ? '<i>原口播</i>' + esc(p.quote.slice(0, 50)) : '') + (p.visual ? '<i>画面</i>' + esc(p.visual.slice(0, 40)) : '') + (p.estimated ? '<i>自动补齐</i>' : '') + '</span></button>';
      }).join('') + '</div>' +
      '<div class="dg-heat-legend"><span class="dg-heat-legend-label">弱</span>' +
      ['#F6E8E4', '#E9C3BD', '#D79A9A', '#A85C6B'].map(function (c, i) { return '<i style="background:' + c + '" title="' + ['弱', '较弱', '较强', '强'][i] + '"></i>'; }).join('') +
      '<span class="dg-heat-legend-label">强</span><span class="dg-heat-legend-note">按四阶段覆盖全片' + (missing.length ? ' · 缺少 ' + missing.map(function (m) { return m + ' 阶段'; }).join('、') : '') + '</span></div>' +
      (missing.length ? '<p class="dg-heat-missing">本片缺少 ' + missing.length + ' 个阶段，补拍建议见下方「全片修改建议」。</p>' : '') + '</div>';
  }

  function indexCardHTML(index, diagnosis, video) {
    var sum = (index && (index.index_summary || index.summary)) || (diagnosis && diagnosis.raw && diagnosis.raw.index_summary) || null;
    var tl = (index && (index.timeline || index.segments)) || [];
    var isDoing = !!(video && (video.index_status === 'indexing' || video.indexStatus === 'indexing' || (sum && sum.status === 'indexing')));
    if (!sum && !tl.length) {
      if (!video || video.video_id.indexOf('sample.') === 0) return '';
      if (isDoing) {
        return '<details class="dg-index-card dg-index-empty"><summary><span class="dg-idx-dot is-pending"></span><b>素材拆解中…</b><span class="dg-idx-meta">索引完成后会自动刷新分段/关键帧/口播</span><span class="dg-idx-open">展开</span></summary>' +
          '<div class="dg-index-body"><div class="dg-kf-empty"><span>正在拆解画面与口播（首次约 30–120 秒），完成后本页会自动刷新。</span></div></div></details>';
      }
      return '<details class="dg-index-card dg-index-empty"><summary><span class="dg-idx-dot is-pending"></span><b>素材索引尚未生成</b><span class="dg-idx-meta">索引后才能看到分段/关键帧/口播</span><span class="dg-idx-open">展开</span></summary>' +
        '<div class="dg-index-body"><div class="dg-kf-empty"><span>上传完成后会自动整理素材；也可以现在手动重建索引（约 30–120 秒）。</span>' +
        '<button class="btn btn-sm" type="button" data-reindex>' + LF.icon('refresh', 14) + ' 重新索引</button></div></div></details>';
    }
    var segN = (sum && (sum.segments_n != null ? sum.segments_n : null)) != null ? sum.segments_n : tl.length;
    var kfN = sum && sum.keyframes_n != null ? sum.keyframes_n : 0;
    if (!tl.length && (!segN || !kfN) && video && video.video_id.indexOf('sample.') !== 0) {
      return '<details class="dg-index-card dg-index-empty"><summary><span class="dg-idx-dot is-pending"></span><b>素材索引未完成</b><span class="dg-idx-meta">还没有分段和关键帧</span><span class="dg-idx-open">展开</span></summary>' +
        '<div class="dg-index-body"><div class="dg-kf-empty"><span>可重新索引（本机自动转写/拆解，约 30–120 秒）。</span>' +
        '<button class="btn btn-sm" type="button" data-reindex>' + LF.icon('refresh', 14) + ' 重新索引</button></div></div></details>';
    }
    var src = (sum && (sum.transcript_source || sum.transcriptSource)) || '';
    var srcLabel = /asr/i.test(src) ? '自动转写' : (src === 'sidecar' ? '字幕/文案' : (src ? src : '—'));
    var chars = sum && (sum.transcript_chars || sum.transcriptChars);
    return '<details class="dg-index-card"><summary><span class="dg-idx-dot"></span><b>素材索引已就绪</b><span class="dg-idx-meta">' + esc(String(segN) + ' 段 · ' + String(kfN) + ' 个关键帧 · 口播 ' + srcLabel) + '</span><span class="dg-idx-open">展开</span></summary>' +
      '<div class="dg-index-body">' +
      '<div class="dg-idx-stats"><span><b>' + esc(segN) + '</b>时间轴分段</span><span><b>' + esc(kfN) + '</b>关键帧</span><span><b>' + esc(chars != null ? chars : '—') + '</b>口播字数</span><span><b>' + esc(srcLabel) + '</b>文本来源</span></div>' +
      (tl.length ? '<ol class="dg-idx-segs">' + tl.slice(0, 8).map(function (x) {
        return '<li><button type="button" data-seek="' + (x.start || 0) + '"><span>' + esc(((x.start || 0) + '–' + (x.end || 0) + 's')) + '</span>' +
          '<b>' + esc(cleanText(x.role_label || x.name || x.summary || '').slice(0, 16)) + '</b>' +
          '<em>' + esc(cleanText((x.transcript && x.transcript.text) || '').slice(0, 30)) + '</em></button></li>';
      }).join('') + (tl.length > 8 ? '<li class="dg-idx-more">还有 ' + (tl.length - 8) + ' 段…</li>' : '') + '</ol>' : '') +
      '</div></details>';
  }

  function chartsHTML(diagnosis, index, video) {
    var dims = diagnosis ? diagnosis.dimensions : [];
    var radar = '';
    if (dims.length >= 3) {
      radar = '<div class="dg-chart-card"><div class="dg-chart-head"><b>' + gloss('dimension', '效果维度') + '</b><span>满分 100</span></div>' +
        '<div class="dg-radar-wrap"><canvas id="dgRadar" width="420" height="300"></canvas></div></div>';
    } else if (dims.length) {
      radar = '<div class="dg-chart-card"><div class="dg-chart-head"><b>' + gloss('dimension', '效果维度') + '</b><span>维度不足 3 项时用维度条展示</span></div></div>';
    }
    var bars = '<div class="dg-chart-card"><div class="dg-chart-head"><b>维度得分</b><span>越低越优先改</span></div>' +
      (dims.length ? '<div class="dg-bars">' + dims.map(function (d) {
        var v = Number(d.score) || 0;
        return '<div class="dg-bar"><span class="dg-bar-label">' + gloss('dimension', v, d.name) + (d.estimated ? '<span class="dg-est">估算</span>' : '') + '</span>' +
          '<span class="dg-bar-track"><i style="width:' + Math.max(2, Math.min(100, v)) + '%"></i></span>' +
          '<b>' + (isFinite(v) ? Math.round(v * 10) / 10 : '—') + '</b></div>';
      }).join('') + '</div>' : '<p class="dg-empty-text">维度数据将在诊断完成后显示。</p>') + '</div>';
    var indicators = '<div class="dg-chart-card"><div class="dg-chart-head"><b>' + gloss('dei', '指标明细') + '</b><span>都有通俗解释</span></div>' +
      '<table class="dg-ind-table"><tbody>' + (diagnosis ? diagnosis.indicators.map(function (r) {
        return '<tr><th>' + esc(r.label) + '</th><td>' + esc(r.value == null ? '—' : r.value) + '</td><td>' + esc(r.note || '') + '</td></tr>';
      }).join('') : '') + '</tbody></table></div>';
    return '<section class="dg-charts">' + radar + '' + '<div class="dg-charts-side">' + bars + indicators + '</div>' + timelineHeat(diagnosis, index, video) + '</section>';
  }
  function reasonsHTML(diagnosis, video) {
    if (!diagnosis) return '';
    var dur = (video && video.duration_s) || (CURRENT_STAGES && CURRENT_STAGES.duration) || 0;
    var kr = diagnosis.keyReasons || [];
    if (kr.length) {
      return '<section class="dg-block dg-reasons-block"><h2>3 个关键原因</h2>' +
        '<p class="dg-seg-note">每条都按「现象 → 对观众的影响 → 先改什么」说清楚；点时间可跳到对应画面。</p>' +
        kr.map(function (it, i) {
          var seg = it.index_ref ? ((CURRENT_STAGES && CURRENT_STAGES.timeline) || []).filter(function (x) { return x.id === it.index_ref; })[0] : null;
          var start = it.start != null ? it.start : (seg ? seg.start : null);
          if (start == null && it.time_range) { var m = String(it.time_range).match(/(\d+(?:\.\d+)?)/); if (m) start = Number(m[1]); }
          var quote = seg ? LF.timeline.textOf(seg) : '';
          var visual = seg ? LF.timeline.visualOf(seg) : '';
          var seek = LF.timeline.clamp(start == null ? 0 : start, dur);
          var win = it.time_range || (seg ? ((Math.round(seg.start * 10) / 10) + '–' + (Math.round(seg.end * 10) / 10) + 's') : '');
          return '<article class="dg-reason"><div class="dg-reason-no">' + (i + 1) + '</div><div class="dg-reason-main">' +
            '<div class="dg-reason-title"><b>' + esc(it.title) + '</b>' +
            (win ? '<button class="dg-time-tag" type="button" data-seek="' + seek + '">' + esc(win) + ' · 跳到 ' + Math.round(seek * 10) / 10 + 's</button>' : '') + '</div>' +
            (it.detail ? '<p class="dg-reason-detail">' + esc(it.detail) + '</p>' : '') +
            (quote ? '<p class="dg-reason-evidence"><i>本片原话</i>「' + esc(quote) + '」</p>' : '') +
            (visual ? '<p class="dg-reason-evidence"><i>本片画面</i>' + esc(visual) + '</p>' : '') +
            '</div></article>';
        }).join('') + '</section>';
    }
    return '<section class="dg-block dg-reasons-block"><h2>3 个关键原因</h2>' +
      '<p class="dg-seg-note">每条都按「现象 → 对观众的影响 → 先改什么」说清楚；点时间可跳到对应画面。</p>' +
      diagnosis.issues.slice(0, 3).map(function (it, i) {
        var seg = it.segment ? ((CURRENT_STAGES && CURRENT_STAGES.timeline) || []).filter(function (x) { return x.id === it.segment; })[0] : null;
        var start = it.start != null ? it.start : (seg ? seg.start : null);
        if (start == null && it.time_window) {
          var _m = String(it.time_window).match(/(\d+(?:\.\d+)?)/);
          if (_m) start = Number(_m[1]);
        }
        var win = it.time_window || (seg ? ((Math.round(seg.start * 10) / 10) + '–' + (Math.round(seg.end * 10) / 10) + 's') : '');
        var quote = it.quote || (seg ? LF.timeline.textOf(seg) : '');
        var visual = it.visual || (seg ? LF.timeline.visualOf(seg) : '');
        var seek = LF.timeline ? LF.timeline.clamp(start == null ? 0 : start, dur) : (start || 0);
        return '<article class="dg-reason">' +
          '<div class="dg-reason-no">' + (i + 1) + '</div><div class="dg-reason-main">' +
          '<div class="dg-reason-title"><b>' + esc(it.title) + '</b>' +
          (win ? '<button class="dg-time-tag" type="button" data-seek="' + seek + '" title="跳到 ' + seek + ' 秒">' + esc(win) + ' · 跳到 ' + Math.round(seek * 10) / 10 + 's</button>' : '') + '</div>' +
          (it.detail ? '<p class="dg-reason-detail">' + esc(it.detail) + '</p>' : '') +
          (quote ? '<p class="dg-reason-evidence"><i>本片原话</i>「' + esc(quote) + '」</p>' : '') +
          (visual ? '<p class="dg-reason-evidence"><i>本片画面</i>' + esc(visual) + '</p>' : '') +
          '</div></article>';
      }).join('') + '</section>';
  }
  function normCmp(v) {
    return String(v || '').toLowerCase().replace(/[^0-9a-z\u4e00-\u9fa5]/g, '');
  }
  function stageIdOf(st) {
    var v = String(st.stage_label || st.stage || st.role || '').toLowerCase();
    if (/hook|钩子/.test(v)) return 'hook';
    if (/mechanism|福利|权益/.test(v)) return 'mechanism';
    if (/cta|进房|引导/.test(v)) return 'cta';
    return 'product';
  }
  function bigrams(str) {
    var out = [];
    for (var i = 0; i < str.length - 1; i++) out.push(str.slice(i, i + 2));
    return out;
  }
  function similarText(a, b) {
    if (!a || !b) return false;
    if (a === b) return true;
    if (a.length >= 8 && b.length >= 8 && (a.indexOf(b) >= 0 || b.indexOf(a) >= 0)) return true;
    var A = {}, B = {}, inter = 0, union = 0;
    bigrams(a).forEach(function (g) { if (!A[g]) { A[g] = 1; union++; } });
    bigrams(b).forEach(function (g) { if (!B[g]) { B[g] = 1; if (!A[g]) union++; } });
    if (!union) return false;
    Object.keys(A).forEach(function (g) { if (B[g]) inter++; });
    return inter / union >= 0.7;
  }
  function dedupeAdviceSteps(steps) {
    var out = [], extras = [], stageRw = {}, stageVis = {}, stageIssue = {}, productN = 0;
    (steps || []).forEach(function (st) {
      var sid = stageIdOf(st);
      var rw = normCmp(st.rewrite), vis = normCmp(st.visual), iss = normCmp(st.issue);
      function hit(map, text) {
        var list = map[sid] || [];
        for (var i = 0; i < list.length; i++) if (similarText(list[i], text || '')) return true;
        return false;
      }
      function similarRewrite(a, b) {
        if (similarText(a, b)) return true;
        return a.length >= 20 && b.length >= 20 && a.slice(0, 20) === b.slice(0, 20) && Math.abs(a.length - b.length) <= 16;
      }
      function hitRw(text) {
        var list = stageRw[sid] || [];
        for (var ii = 0; ii < list.length; ii++) if (similarRewrite(list[ii], text || '')) return true;
        return false;
      }
      var dupRw = rw && hitRw(rw);
      var dupVis = vis && hit(stageVis, vis);
      var dup = dupRw || dupVis;
      if (sid === 'product') { productN++; if (productN > 2) dup = true; }
      if (dup) {
        extras.push({
          segment_id: st.index_ref || st.segment_id || '',
          stage: st.stage_label || st.stage || (sid === 'product' ? '产品介绍' : sid),
          time_range: { start: st.start, end: st.end, label: st.time_label },
          reason: productN > 2 ? '产品段已选够需要改的片段，这段保持原样' : '与前面改法重复/近似，这段保持原样'
        });
        return;
      }
      if (rw) { stageRw[sid] = stageRw[sid] || []; stageRw[sid].push(rw); }
      if (vis) { stageVis[sid] = stageVis[sid] || []; stageVis[sid].push(vis); }
      if (iss) { stageIssue[sid] = stageIssue[sid] || []; stageIssue[sid].push(iss); }
      out.push(st);
    });
    return { steps: out, extras: extras };
  }
  function summaryBanner(summary, changedN, keptN) {
    if (!summary) return '';
    var msg = summary.message || ('共 ' + (summary.segments_total || (changedN + keptN)) + ' 段，建议修改 ' + (summary.changed_n || changedN) + ' 段，其余 ' + (summary.kept_n != null ? summary.kept_n : keptN) + ' 段保持');
    var sub = [];
    if (summary.reviewed_coverage_pct != null) sub.push('分析覆盖 ' + summary.reviewed_coverage_pct + '%');
    if (summary.changed_coverage_pct != null) sub.push('改动覆盖 ' + summary.changed_coverage_pct + '%');
    return '<div class="dg-advice-summary"><b>' + esc(msg) + '</b>' +
      '<span>' + (sub.length ? esc(sub.join(' · ')) : '只改最值得改的段，其余保持原样') + '</span></div>';
  }
  function keptHTML(kept, dur) {
    if (!kept || !kept.length) return '';
    var seen = {};
    var items = kept.filter(function (k) {
      var key = String((k.segment_id || '') + '|' + (k.time_range && (k.time_range.label || k.time_range.start) || k.time_label || ''));
      if (seen[key]) return false; seen[key] = 1; return true;
    });
    if (!items.length) return '';
    return '<div class="dg-kept"><div class="dg-kept-head"><b>其余 ' + items.length + ' 段保持不变</b><span>这些段已有可用信息，不重写；点时间可查看原片</span></div>' +
      '<div class="dg-kept-strip">' + items.map(function (k) {
        var tw = k.time_range;
        var start = tw && typeof tw === 'object' ? Number(tw.start || 0) : Number(k.start || 0);
        var label = (tw && typeof tw === 'object' ? (tw.label || ((Math.round(Number(tw.start || 0) * 10) / 10) + '–' + (Math.round(Number(tw.end || 0) * 10) / 10) + 's')) : (k.time_label || (tw || '')));
        var seek = LF.timeline ? LF.timeline.clamp(start, dur) : start;
        var stage = k.stage_label || k.stage || '';
        if (/^(hook|product|mechanism|cta)$/i.test(String(stage))) {
          stage = { hook: '钩子', product: '产品介绍', mechanism: '福利机制', cta: '进房引导' }[String(stage).toLowerCase()];
        }
        return '<button type="button" class="dg-kept-chip" data-seek="' + seek + '" title="跳到 ' + seek + ' 秒">' +
          '<b>' + esc(stage || '保持') + '</b><em>' + esc(label) + '</em><span>' + esc(k.reason || '这段已有可用信息，保持原样') + '</span></button>';
      }).join('') + '</div></div>';
  }
  function adviceHTML(diagnosis, video) {
    if (!diagnosis) return '';
    var dur = (video && video.duration_s) || (CURRENT_STAGES && CURRENT_STAGES.duration) || 0;
    var summary = diagnosis.adviceSummary || null;
    var kept = (diagnosis.keptSegments || []).slice();
    var dedup = dedupeAdviceSteps(diagnosis.steps || []);
    var steps = dedup.steps;
    dedup.extras.forEach(function (k) { kept.push(k); });
    if (summary && dedup.extras.length) {
      var _total = summary.segments_total || (steps.length + kept.length);
      summary = Object.assign({}, summary, { changed_n: steps.length, kept_n: kept.length, segments_total: _total });
      summary.message = '共 ' + _total + ' 段，建议修改 ' + steps.length + ' 段，其余 ' + kept.length + ' 段保持';
    }
    var banner = summaryBanner(summary, steps.length, kept.length);
    var keptBar = summary ? keptHTML(kept, dur) : '';
    var note = summary
      ? '<p class="dg-seg-note">只展示建议修改的段（' + steps.length + ' 段）；每段给出原句、完整改写、具体画面和原因；未改的段在下方「保持不变」。</p>'
      : '<p class="dg-seg-note">按时间轴逐段给出改法；点「跳到这段」显示目标秒数并跳转。</p>';
    var missingAdv = diagnosis.missingStageAdvice || [];
    var missingHTML = (missingAdv.length ? '<div class="dg-missing-advice">' + missingAdv.map(function (m) {
      var tw = m.time_range;
      var start = (tw && typeof tw === 'object' && tw.start != null) ? Number(tw.start) : 0;
      var seek = LF.timeline ? LF.timeline.clamp(start, dur) : start;
      var label = m.label || m.stage || '';
      var adv = m.advice || m.detail || m.suggestion || ('本片缺少「' + label + '」阶段，建议补拍/补说。');
      return '<article class="dg-step-card is-missing-stage" data-step-start="' + seek + '">' +
        '<header class="dg-step-head"><span class="dg-step-no">!</span><span class="dg-stage-chip is-missing">缺少' + esc(label) + '阶段 · 补拍/补说</span>' +
        (tw && typeof tw === 'object' ? '<span class="dg-step-time">' + esc((Math.round(Number(tw.start || 0) * 10) / 10) + '–' + (Math.round(Number(tw.end || 0) * 10) / 10) + 's') + '</span>' : '') + '</header>' +
        '<p class="dg-step-rewrite">' + esc(adv) + '</p>' +
        '<div class="dg-step-foot"><button class="btn btn-sm" type="button" data-seek="' + seek + '">' + LF.icon('play', 13) + ' 跳到这段 · ' + Math.round(seek * 10) / 10 + 's</button></div></article>';
    }).join('') + '</div>' : '');
    function stepLabel(st) {
      if (st.stage_label) return st.stage_label;
      if (st.stage) return st.stage;
      var seg = stageByStart(st.start, dur);
      return seg ? seg.label : '';
    }
    if (steps.length) {
      return '<section class="dg-block dg-advice-block" id="dgSegmentAdvice"><h2>全片修改建议</h2>' + banner + note +
        '<div class="dg-changed-head">建议修改 ' + steps.length + ' 段</div>' +
        steps.map(function (st, i) {
          var seek = LF.timeline ? LF.timeline.clamp(st.start, dur) : Number(st.start) || 0;
          var stLabel = stepLabel(st);
          return '<article class="dg-step-card" data-step-start="' + seek + '" data-step-end="' + (Number(st.end) || 0) + '">' +
            '<header class="dg-step-head"><span class="dg-step-no">' + (st.order || (i + 1)) + '</span>' +
            (stLabel ? '<span class="dg-stage-chip' + (st.stage_missing ? ' is-missing' : '') + '">' + esc(stLabel) + (st.stage_missing ? ' · 缺少阶段' : '') + '</span>' : '') +
            '<span class="dg-step-time">' + esc(st.time_label) + '</span>' +
            (st.priority ? '<span class="dg-prio">' + esc(st.priority) + '</span>' : '') +
            '<b class="dg-step-issue">' + esc(st.issue || (st.stage_missing ? '本片缺少这一阶段：补拍/补说建议见下' : '这一段可以更具体')) + '</b></header>' +
            '<div class="dg-step-body">' +
            (st.quote ? '<p class="dg-step-quote"><i>原台词</i>「' + esc(st.quote) + '」</p>' : '') +
            (st.rewrite ? '<p class="dg-step-rewrite"><i>改成（可直接照读）</i>' + esc(st.rewrite) + '</p>' : '') +
            (st.visual ? '<p class="dg-step-visual"><i>画面怎么改</i>' + esc(st.visual) + '</p>' : '') +
            (st.why ? '<p class="dg-step-why"><i>为什么</i>' + esc(st.why) + '</p>' : '') +
            '</div>' +
            '<div class="dg-step-foot"><button class="btn btn-sm" type="button" data-seek="' + seek + '">' + LF.icon('play', 13) + ' 跳到这段 · ' + Math.round(seek * 10) / 10 + 's</button></div>' +
            '</article>';
        }).join('') + missingHTML + keptBar + '</section>';
    }
    var arr = diagnosis.segmentAdvice || [];
    return '<section class="dg-block dg-advice-block" id="dgSegmentAdvice"><h2>全片修改建议</h2>' + banner +
      (arr.length ? '<p class="dg-seg-note">按素材索引时间轴逐段给出改法；点时间可跳到对应画面。</p>' +
        arr.map(function (a) {
          var seek = LF.timeline ? LF.timeline.clamp(a.start, dur) : Number(a.start) || 0;
          return '<article class="dg-seg-advice" data-step-start="' + seek + '">' +
            '<header><button class="dg-seg-time" type="button" data-seek="' + seek + '">' + esc(a.time_range) + ' · ' + Math.round(seek * 10) / 10 + 's</button>' +
            (a.stage_label ? '<span class="dg-stage-chip">' + esc(a.stage_label) + '</span>' : '') +
            (a.priority ? '<span class="dg-prio">' + esc(a.priority) + '</span>' : '') + '<b>' + esc(a.issue) + '</b></header>' +
            ((a.transcript || a.visual) ? '<div class="dg-seg-facts">' +
              (a.transcript ? '<p><i>原台词</i>「' + esc(a.transcript) + '」</p>' : '') +
              (a.visual ? '<p><i>本片画面</i>' + esc(a.visual) + '</p>' : '') + '</div>' : '') +
            (a.after ? '<p class="dg-step-rewrite"><i>改成（可直接照读）</i>' + esc(a.after) + '</p>' : '') +
            (a.visual_fix ? '<p class="dg-visual-fix"><i>画面怎么改</i>' + esc(a.visual_fix) + '</p>' : '') +
            (a.why ? '<p class="dg-step-why"><i>为什么</i>' + esc(a.why) + '</p>' : '') +
            '</article>';
        }).join('') : '<p class="dg-empty-text">素材索引时间轴生成后会按全片逐段给出建议。</p>') + keptBar + missingHTML + '</section>';
  }
  function conclusionHTML(diagnosis, video) {
    var low = diagnosis.low;
    return '<section class="dg-result ' + (low ? 'is-low' : '') + '">' +
      '<div class="dg-conclusion">' +
      '<div class="dg-conclusion-score"><span class="dg-score-wrap"><span class="dg-score">' + esc(String(diagnosis.scoreDisplay || diagnosis.score).replace(/\s*\/\s*100\s*$/, '')) + '</span><span class="dg-score-unit">/100</span></span>' +
      (low ? '<span class="dg-tier dg-tier-lowconf">' + esc(diagnosis.levelLabel || '低置信参考（缺口播文案/仅画面）') + '</span>'
        : (diagnosis.levelLabel ? '<span class="dg-tier dg-tier-' + esc(diagnosis.levelCode) + '">' + esc(diagnosis.levelLabel) + '</span>' : '<span class="dg-tier dg-tier-na">—</span>')) +
      '<button type="button" class="dg-q" data-gloss="confidence" data-gloss-value="' + attr(diagnosis.confidence === 'low' ? '低置信' : '正常') + '" aria-label="置信度说明">?</button></div>' +
      '<p class="dg-metric">' + gloss('dei', diagnosis.score) + (low ? ' · <span class="dg-lowconf">低置信参考 · 需补口播后复评</span>' : '') + '</p>' +
      '<p class="dg-conclusion-text">' + esc(diagnosis.conclusion) + '</p>' +
      (diagnosis.caliber ? '<p class="dg-caliber">' + LF.icon('info', 13) + ' ' + esc(diagnosis.caliber) + '</p>' : '') +
      (low ? '<button class="btn btn-sm dg-rerun" type="button" data-lowconf-rerun>' + LF.icon('refresh', 14) + ' 补口播文案后重跑</button>' : '') +
      '</div></section>';
  }

  var DG_UX_STAGES = ['读取索引', '计算维度', '生成关键原因', '生成逐段建议'];
  function dgLoadingHTML() {
    return '<div class="page v31-dg dg-loading-page" data-page="diagnose">' +
      '<div class="ux-progress" id="dgProgress" data-state="running">' +
      '<div class="ux-progress-head"><b>正在准备诊断</b><span class="ux-pct">12%</span></div>' +
      '<div class="ux-bar"><i class="ux-fill" style="width:12%"></i></div>' +
      '<div class="ux-steps">' + DG_UX_STAGES.map(function (name, i) {
        return '<span class="ux-step' + (i === 0 ? ' is-on' : '') + '"><i></i>' + name + '</span>';
      }).join('') + '</div>' +
      '<p class="ux-note" id="dgProgressNote">正在读取素材索引，准备维度与建议…</p></div>' +
      '<div class="dg-loading-skeleton"><div class="dg-skel-card"></div><div class="dg-skel-card"></div><div class="dg-skel-card"></div></div></div>';
  }
  function dgSetProgress(pct, stageIdx, note) {
    var root = document.getElementById('dgProgress');
    if (!root) return;
    pct = Math.max(0, Math.min(100, Math.round(Number(pct) || 0)));
    var fill = root.querySelector('.ux-fill'); if (fill) fill.style.width = pct + '%';
    var label = root.querySelector('.ux-pct'); if (label) label.textContent = pct + '%';
    var steps = root.querySelectorAll('.ux-step');
    for (var i = 0; i < steps.length; i++) {
      steps[i].classList.toggle('is-done', i < stageIdx);
      steps[i].classList.toggle('is-on', i === stageIdx);
    }
    var n = root.querySelector('.ux-note'); if (n && note) n.textContent = note;
  }

  function renderDetail(ctx, video) {
    var el = ctx.el;
    el.innerHTML = dgLoadingHTML();
    var p = loadIndex(video).then(function (x) { dgSetProgress(30, 1, '已读取素材索引，正在计算维度…'); return x; });
    var pDiag = loadDiagnosis(video).then(function (x) { dgSetProgress(60, 2, '已计算维度，正在生成关键原因…'); return x; });
    var pAdv = loadAdvice(video).then(function (x) { dgSetProgress(84, 3, '已生成逐段建议，正在整理页面…'); return x; });
    Promise.all([p, pDiag, pAdv, loadGlossary(video)]).then(function (res) {
      var index = res[0], diagnosis = res[1], adv = res[2];
      var _dur = Number(video.duration_s) || Number(index && (index.duration_s || (index.index_summary && index.index_summary.duration_s))) || 0;
      var _canon = (index && (index.index || index)) || {};
      var _rawStages = (index && index.stages) || (diagnosis && diagnosis.stages) || ((diagnosis && diagnosis.raw && diagnosis.raw.stages) || (_canon.stages || null));
      var _stages = LF.timeline ? LF.timeline.buildStages(((index && (index.timeline || index.segments)) || _canon.timeline || []), _dur, _rawStages) : null;
      if (_stages && _canon.coverage) _stages.coverage = _canon.coverage;
      if (_stages) {
        CURRENT_STAGES = _stages;
        if (diagnosis && diagnosis.coverage && diagnosis.coverage.coverage_pct != null) { _stages.coverage.coverage_pct = diagnosis.coverage.coverage_pct; }
        if (diagnosis && diagnosis.missingStages && diagnosis.missingStages.length) { _stages.missing_stages = diagnosis.missingStages; }
        if (!video.duration_s) video.duration_s = _stages.duration;
      }
      if (!diagnosis) {
        el.innerHTML = '<div class="page v31-dg"><div class="dg-empty-state"><h1>诊断暂时没有完成</h1><p>诊断服务未返回结果，可重试或换一条视频。</p><div class="dg-picker-actions"><button class="btn btn-primary" type="button" data-retry>重试诊断</button><a class="btn" href="#/diagnose">返回总览</a></div></div></div>';
        bindRetry(el, ctx, video); return;
      }
      if (adv && adv.length) {
        if (adv[0] && adv[0].order != null && adv[0].rewrite != null) diagnosis.steps = adv;
        else diagnosis.segmentAdvice = normalizeSegmentAdvice({ segment_advice: adv }, video);
      }
      el.innerHTML = '<div class="page v31-dg" data-page="diagnose">' +
        '<header class="dg-head"><a class="dg-back" href="#/diagnose">' + LF.icon('arrowLeft', 16) + ' 诊断总览</a>' +
        '<div class="dg-head-main"><h1>' + esc(video.name) + '</h1><p>' + esc(video.project_name || '我的视频') + ' · ' + fmtDur(video.duration_s) +
        (CURRENT_STAGES ? ' · 覆盖 ' + esc(CURRENT_STAGES.coverage.coverage_pct) + '%（' + esc(CURRENT_STAGES.coverage.covered_s) + '/' + esc(CURRENT_STAGES.coverage.duration_s) + 's）· ' + esc(CURRENT_STAGES.present_count) + '/4 阶段' : '') + (video.diagnosed_at ? ' · 诊断于 ' + esc(fmtTime(video.latest_diagnosis && video.latest_diagnosis.created_at || video.diagnosed_at)) : '') + '</p></div>' +
        '<button class="btn btn-sm" type="button" data-reanalyze>' + LF.icon('refresh', 15) + ' 重新分析</button></header>' +
        '<div class="dg-grid">' +
        '<section class="dg-left"><div class="dg-player-block">' + playerHTML(video) + indexCardHTML(index, diagnosis, video) + keyframeStrip(index, video, diagnosis) + '</div></section>' +
        '<section class="dg-right"><div class="dg-right-top">' + conclusionHTML(diagnosis, video) + '</div>' +
        chartsHTML(diagnosis, index, video) + reasonsHTML(diagnosis, video) + adviceHTML(diagnosis, video) +
        '<section class="dg-ask"><div class="dg-ask-head"><b>还想问这条视频？</b><span>带上这条视频的上下文，继续问 AI</span></div>' +
        '<form class="dg-ask-form" id="dgAskForm"><input class="input" id="dgAskInput" type="text" placeholder="例如：这条视频为什么没把人带进直播间？" autocomplete="off"><button class="btn btn-primary" type="submit">继续问 AI</button></form></section>' +
        '<details id="dgCompare" class="dg-more"><summary>历史对比</summary><div id="dgCompareBody" class="dg-more-body"><p class="dg-empty-text">加载中…</p></div></details>' +
        '</section></div></div>';
      bindDetail(el, ctx, video, diagnosis, index);
      if (LF.__dgIndexHandler) { try { document.removeEventListener('lf:workspace:index', LF.__dgIndexHandler); } catch (e7) { /* noop */ } }
      LF.__dgIndexHandler = function (ev) {
        try {
          var d = ev && ev.detail || {};
          if (d.videoId && d.videoId === video.video_id && LF.pages.diagnose && location.hash.indexOf('#/diagnose?video=') === 0) {
            renderDetail(ctx, video);
          }
        } catch (e8) { /* noop */ }
      };
      document.addEventListener('lf:workspace:index', LF.__dgIndexHandler);
      // 术语本片值：优先用诊断 id 再取一次 glossary（不阻塞渲染，hover 时读取最新映射）
      if (diagnosis.id) setTimeout(function () { loadGlossary(video, diagnosis.id); }, 120);
      var panel = ctx.params && ctx.params.panel;
      if (panel === 'advice') setTimeout(function () { var x = el.querySelector('#dgSegmentAdvice'); if (x) x.scrollIntoView({ block: 'start' }); }, 350);
      if (panel === 'charts') setTimeout(function () { var x = el.querySelector('.dg-charts'); if (x) x.scrollIntoView({ block: 'start' }); }, 350);
      if (panel === 'index') setTimeout(function () { var x = el.querySelector('.dg-index-card'); if (x) { x.open = true; x.scrollIntoView({ block: 'center' }); } }, 350);
      if (panel === 'heat') setTimeout(function () { var x = el.querySelector('.dg-heat'); if (x) x.scrollIntoView({ block: 'center' }); }, 350);
      if (panel === 'reasons') setTimeout(function () { var x = el.querySelector('.dg-reasons-block'); if (x) x.scrollIntoView({ block: 'start' }); }, 350);
      if (panel === 'seek') setTimeout(function () { var x = el.querySelector('.dg-step-card'); if (x) x.scrollIntoView({ block: 'center' }); }, 350);
      if (panel === 'missing') setTimeout(function () { var x = el.querySelector('.dg-missing-advice'); if (x) x.scrollIntoView({ block: 'center' }); }, 350);
      if (panel === 'kept') setTimeout(function () { var x = el.querySelector('.dg-kept'); if (x) x.scrollIntoView({ block: 'center' }); }, 350);
      if (panel === 'changed') setTimeout(function () { var x = el.querySelector('.dg-changed-head'); if (x) x.scrollIntoView({ block: 'center' }); }, 350);
      if (panel === 'product') setTimeout(function () {
        var cards = el.querySelectorAll('.dg-advice-block .dg-step-card');
        for (var ci = 0; ci < cards.length; ci++) {
          var chip = cards[ci].querySelector('.dg-stage-chip');
          if (chip && /产品/.test(chip.textContent || '')) { cards[ci].scrollIntoView({ block: 'center' }); break; }
        }
      }, 350);
      if (ctx.params && ctx.params.tip) setTimeout(function () { showGlossTip(el.querySelector('[data-gloss="' + ctx.params.tip + '"]')); }, 500);
    }).catch(function (err) {
      el.innerHTML = '<div class="page v31-dg"><div class="dg-empty-state"><h1>读取失败</h1><p>' + esc(err && (err.message || err.status || err)) + '</p><div class="dg-picker-actions"><button class="btn btn-primary" type="button" data-retry-detail>重试</button><a class="btn" href="#/diagnose">返回总览</a></div></div></div>';
      var rb = el.querySelector('[data-retry-detail]');
      if (rb) rb.addEventListener('click', function () { renderDetail(ctx, video); });
    });
  }
  function paintRadar(canvas, dims) {
    if (!canvas || !dims || dims.length < 3) return;
    var ctx = canvas.getContext('2d');
    var w = canvas.width = canvas.clientWidth * (window.devicePixelRatio || 1);
    var h = canvas.height = (canvas.clientHeight || 300) * (window.devicePixelRatio || 1);
    ctx.scale(window.devicePixelRatio || 1, window.devicePixelRatio || 1);
    var cw = canvas.clientWidth, ch = canvas.clientHeight || 300;
    var cx = cw / 2, cy = ch / 2 + 4, R = Math.min(cw, ch) / 2 - 40;
    var n = dims.length, start = -Math.PI / 2;
    var grid = cssVar('--lf-border-1', '#E8E4E1'), label = cssVar('--lf-text-3', '#7C6470');
    var line = cssVar('--lf-btn-primary-bg', '#8E4152'), fill = 'rgba(142,65,82,.14)';
    ctx.clearRect(0, 0, cw, ch);
    for (var r = 1; r <= 4; r++) {
      ctx.beginPath();
      for (var i = 0; i < n; i++) {
        var a = start + i * 2 * Math.PI / n;
        var x = cx + Math.cos(a) * R * r / 4, y = cy + Math.sin(a) * R * r / 4;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.closePath(); ctx.strokeStyle = grid; ctx.lineWidth = 1; ctx.stroke();
    }
    for (var j = 0; j < n; j++) {
      var ang = start + j * 2 * Math.PI / n;
      ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx + Math.cos(ang) * R, cy + Math.sin(ang) * R); ctx.strokeStyle = grid; ctx.stroke();
      ctx.fillStyle = label; ctx.font = '12px "Microsoft YaHei",sans-serif'; ctx.textAlign = Math.abs(Math.cos(ang)) < 0.25 ? 'center' : (Math.cos(ang) > 0 ? 'left' : 'right');
      ctx.fillText(dims[j].name, cx + Math.cos(ang) * (R + 14), cy + Math.sin(ang) * (R + 14) + 4);
    }
    ctx.beginPath();
    dims.forEach(function (d, k) {
      var aa = start + k * 2 * Math.PI / n;
      var rr = R * Math.max(0, Math.min(100, Number(d.score) || 0)) / 100;
      var x = cx + Math.cos(aa) * rr, y = cy + Math.sin(aa) * rr;
      if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.closePath(); ctx.fillStyle = fill; ctx.fill(); ctx.strokeStyle = line; ctx.lineWidth = 2; ctx.stroke();
  }

  /* ---------------- 交互 ---------------- */
  function bindDetail(el, ctx, video, diagnosis, index) {
    var v = el.querySelector('#dgVideo');
    var err = el.querySelector('#dgVideoError');
    if (v) {
      v.addEventListener('error', function () { if (err) err.hidden = false; });
      v.addEventListener('loadedmetadata', function () { if (err) err.hidden = true; });
    }
    var retryV = el.querySelector('#dgVideoRetry');
    if (retryV) retryV.addEventListener('click', function () {
      if (!v) return; if (err) err.hidden = true;
      var src = v.getAttribute('src'); v.setAttribute('src', ''); setTimeout(function () { v.setAttribute('src', src); v.load(); }, 60);
    });
    // 统一 seek：时间轴/关键帧/热力/建议/关键原因共用 0≤t≤duration 校验
    var _dur = (CURRENT_STAGES && CURRENT_STAGES.duration) || Number(video.duration_s) || (v && v.duration) || 0;
    LF.timeline.bindSeek(el, v, _dur, function (target, btn, info) {
      if (btn && btn.classList) btn.classList.add('is-on');
      var note = el.querySelector('.dg-seek-note');
      if (!note) {
        note = document.createElement('div'); note.className = 'dg-seek-note';
        var grid = el.querySelector('.dg-grid'); if (grid) grid.parentNode.insertBefore(note, grid);
      }
      note.textContent = '已跳到 ' + Math.round(target * 10) / 10 + ' 秒' + (info && info.clamped ? '（原值超出视频时长，已校正）' : '') + (v && Math.abs((v.currentTime || 0) - target) > 0.5 ? ' · 播放器加载中' : '');
    });
    // 雷达
    var canvas = el.querySelector('#dgRadar');
    if (canvas) setTimeout(function () { paintRadar(canvas, diagnosis.dimensions); }, 80);
    // 关闭/重分析
    var re = el.querySelector('[data-reanalyze]');
    if (re) re.addEventListener('click', function () {
      re.disabled = true; re.textContent = '分析中…';
      var right = el.querySelector('.dg-right');
      if (right) right.style.opacity = '.5';
      loadDiagnosis(video).then(function (d) {
        re.disabled = false; re.innerHTML = LF.icon('refresh', 15) + ' 重新分析';
        if (right) right.style.opacity = '';
        if (d) { renderDetail(ctx, video); if (LF.toast) LF.toast({ type: 'ok', msg: '诊断已更新' }); }
        else if (LF.toast) LF.toast({ type: 'warn', msg: '这次没有拿到新结果，请稍后重试' });
      });
    });
    var lr = el.querySelector('[data-lowconf-rerun]');
    if (lr) lr.addEventListener('click', function () { if (re) re.click(); });
    // 继续问 AI
    var form = el.querySelector('#dgAskForm');
    if (form) form.addEventListener('submit', function (e) {
      e.preventDefault();
      var input = el.querySelector('#dgAskInput');
      var q = (input && input.value || '').trim();
      if (!q) { if (LF.toast) LF.toast({ type: 'warn', msg: '先写下你想问的问题' }); if (input) input.focus(); return; }
      location.hash = '#/assistant?video=' + encodeURIComponent(video.video_id) + '&ask=' + encodeURIComponent(q);
    });
    // 历史对比
    var cmp = el.querySelector('#dgCompare');
    if (cmp) cmp.addEventListener('toggle', function () {
      if (!cmp.open) return;
      var body = el.querySelector('#dgCompareBody');
      if (!body || body.getAttribute('data-loaded')) return;
      body.setAttribute('data-loaded', '1');
      req('/api/compare?video_id=' + encodeURIComponent(video.video_id), {}, 8000).then(function (d) {
        var c = (d && d.data) || d || {};
        if (c.score_delta == null && !c.issues_fixed && !c.issues_new) { body.innerHTML = '<p class="dg-empty-text">这是该视频的第一个诊断版本，暂无历史对比。</p>'; return; }
        var follow = (c.advice_followups || []).map(function (a) { return cleanText(a.title || '') + '：' + (a.status === 'improved' ? '已改善' : '仍需改'); }).join('；');
        body.innerHTML = '<div class="dg-compare"><p>分数变化 <b>' + esc((c.score_delta >= 0 ? '+' : '') + (c.score_delta || 0)) + '</b></p>' +
          '<p>已改善：' + esc((c.issues_fixed || []).join('、') || '无') + '</p><p>新增问题：' + esc((c.issues_new || []).join('、') || '无') + '</p>' +
          (follow ? '<p>建议跟进：' + esc(follow) + '</p>' : '') + '</div>';
      }).catch(function () { body.innerHTML = '<p class="dg-empty-text">历史对比暂不可用（或这是第一个版本）。</p>'; });
    });
    var reIdx = el.querySelectorAll('[data-reindex]');
    for (var ri = 0; ri < reIdx.length; ri++) {
      (function (b) {
        b.addEventListener('click', function () {
          if (b.__busy) return; b.__busy = true;
          var old = b.innerHTML; b.innerHTML = '正在重建索引…';
          req('/api/videos/' + encodeURIComponent(video.video_id) + '/index', { method: 'POST', body: { force: false } }, 180000).then(function () {
            if (LF.toast) LF.toast({ type: 'ok', msg: '索引已重建，正在刷新诊断' });
            renderDetail(ctx, video);
          }).catch(function (err) {
            b.__busy = false; b.innerHTML = old;
            if (LF.toast) LF.toast({ type: 'warn', title: '索引重建失败', msg: (err && err.status === 404 ? '该视频还在处理中，请稍后重试' : '请稍后重试，或到我的视频重新上传') });
          });
        });
      })(reIdx[ri]);
    }
    // 热力段 ↔ 关键帧 / 步骤卡联动
    function linkHeat(start, end, btn) {
      el.querySelectorAll('.dg-heat-seg').forEach(function (x) { x.classList.toggle('is-on', x === btn); });
      var kfs = el.querySelectorAll('.dg-kf, .dg-kf-inline');
      var best = null, bestD = Infinity;
      kfs.forEach(function (k) { k.classList.remove('is-linked'); var t = Number(k.getAttribute('data-seek') || 0); var d = Math.abs(t - start); if (d < bestD) { bestD = d; best = k; } });
      if (best) best.classList.add('is-linked');
      var linked = 0;
      el.querySelectorAll('.dg-step-card').forEach(function (c) {
        var a = Number(c.getAttribute('data-step-start') || 0);
        var b = Number(c.getAttribute('data-step-end') || 0);
        var hit = (a >= start - 0.6 && a <= end + 0.6) || (b >= start && a <= end) || Math.abs(a - start) < 1.2;
        c.classList.toggle('is-linked', hit);
        if (hit) linked++;
      });
      el.querySelectorAll('.dg-seg-advice').forEach(function (c) { c.classList.toggle('is-linked', false); });
      var note = el.querySelector('.dg-heat-link-note');
      if (note) note.textContent = linked ? ('已定位 ' + linked + ' 条相关建议') : '这一段暂无对应建议卡';
      var bar = el.querySelector('.dg-heat');
      if (bar) { bar.setAttribute('data-linked-start', String(start)); }
    }
    el.querySelectorAll('.dg-heat-seg').forEach(function (h) {
      h.addEventListener('click', function () {
        var a = Number(h.getAttribute('data-heat-start') || 0);
        var b = Number(h.getAttribute('data-heat-end') || a + 1);
        linkHeat(a, b, h);
      });
      h.addEventListener('mouseenter', function () { h.classList.add('is-hover'); });
      h.addEventListener('mouseleave', function () { h.classList.remove('is-hover'); });
    });
    bindTips(el);
  }
  function bindRetry(el, ctx, video) {
    var b = el.querySelector('[data-retry]');
    if (b) b.addEventListener('click', function () { renderDetail(ctx, video); });
  }
  // 术语吸附卡
  var tipEl = null;
  function ensureTip() {
    if (tipEl && tipEl.parentNode) return tipEl;
    tipEl = document.createElement('div');
    tipEl.className = 'dg-tipcard';
    tipEl.setAttribute('role', 'tooltip');
    document.body.appendChild(tipEl);
    return tipEl;
  }
  var GLOSS_ALIAS = {
    dei: ['content_power', 'content_score', 'dei', 'score_total'],
    hook: ['hook_power', 'hook'], proof: ['proof_power', 'proof'], mechanism: ['mechanism_power', 'mechanism'],
    cta: ['cta_power', 'cta'], dimension: ['dimension_score', 'dimension'], index: ['video_index', 'index_status'],
    heat: ['timeline_heat', 'timeline'], tier: ['tier', 'level'], confidence: ['confidence', 'low_confidence', 'confidence_low'],
    keyframe: ['keyframe']
  };
  function cleanTemplate(text) {
    if (text == null) return '';
    var t = String(text).trim();
    if (!t) return '';
    if (/[{]|(?:value|band|score|level)\s*[:：]?\s*(?:[}]|$)/.test(t)) return '';
    if (/\{[^}]*\}|\(value\)|\(band\)/i.test(t)) return '';
    return t;
  }
  function glossData(key, rawValue) {
    var cands = (GLOSS_ALIAS[key] || [key]).slice();
    var id = cands[0];
    var rawNum = parseFloat(rawValue);
    // 1) 后端 glossary：current_value / current_reading 已按本片生成
    if (GLOSS_API) {
      var t0 = null;
      for (var ci2 = 0; ci2 < cands.length && !t0; ci2++) {
        t0 = GLOSS_API[cands[ci2]] || GLOSS_API['alias:' + cands[ci2]] || null;
      }
      if (t0) {
        var cv = cleanTemplate(t0.current_value);
        var cr = cleanTemplate(t0.current_reading);
        var exp2 = '';
        var G2 = window.GLOSSARY_V31 || window.GLOSSARY_V3_1;
        if (isFinite(rawNum) && G2 && typeof G2.explain === 'function') {
          try { var e2 = G2.explain(id, rawNum); exp2 = cleanTemplate(e2 && e2.text); } catch (e3) { exp2 = ''; }
        }
        if (exp2) { cv = exp2; cr = ''; }
        if (cv) { cv = String(cv).replace(/本片\s*本片/g, '本片'); if (/分：\s*越高/.test(cv) && !/\d/.test(cv)) cv = ''; }
        if (cr) { cr = String(cr).replace(/本片\s*本片/g, '本片'); }
        return {
          title: cleanTemplate(t0.label || t0.term) || (TERMS[key] && TERMS[key].title) || key,
          def: cleanTemplate(t0.definition || t0.short),
          how: cleanTemplate(t0.how_to_judge || t0.how),
          val: cv || cr,
          for_value: ''
        };
      }
    }
    // 2) 内容层 GLOSSARY_V31：数值型用 explain 生成「本片 55.5 分：…」
    var G = window.GLOSSARY_V31 || window.GLOSSARY_V3_1;
    if (G && typeof G.tip === 'function') {
      try {
        var g = null;
        for (var ci = 0; ci < cands.length; ci++) { var cand = G.tip(cands[ci]); if (cand) { g = cand; id = cands[ci]; break; } }
        if (g) {
          var exp = '';
          if (isFinite(rawNum) && typeof G.explain === 'function') {
            try { var e = G.explain(id, rawNum); exp = cleanTemplate(e && e.text); } catch (e1) { exp = ''; }
          }
          return { title: cleanTemplate(g.term) || key, def: cleanTemplate(g.short), how: cleanTemplate(g.how), val: exp, for_value: '' };
        }
      } catch (e2) { /* fallback */ }
    }
    // 3) 页面内置兜底
    var t = TERMS[key] || {};
    return { title: t.title || key, def: t.def || '', how: t.how || '', for_value: '', val: rawValue && !/正在|—/.test(String(rawValue)) ? String(rawValue) : '' };
  }
  function showGlossTip(target, side) {
    if (!target) return;
    var key = target.getAttribute('data-gloss');
    var raw = target.getAttribute('data-gloss-value') || '';
    if (!key) return;
    var t = glossData(key, raw);
    if (!t || !t.title) return;
    var tip = ensureTip();
    tip.innerHTML = '<b>' + esc(t.title) + '</b><p>' + esc(t.def) + '</p>' +
      (t.how ? '<p class="dg-tip-how"><i>怎么看</i>' + esc(t.how) + '</p>' : '') +
      (t.val ? '<p class="dg-tip-val"><i>本片</i>' + esc(t.val) + '</p>' : '<p class="dg-tip-val dg-tip-none"><i>本片</i>暂无可比数值</p>') +
      (t.for_value ? '<p class="dg-tip-low">' + esc(t.for_value) + '</p>' : '');
    tip.classList.add('is-show');
    var r = target.getBoundingClientRect();
    var tw = Math.min(320, window.innerWidth - 32);
    tip.style.width = tw + 'px';
    var left = Math.max(16, Math.min(window.innerWidth - tw - 16, (side === 'left' ? r.left - tw - 10 : r.left + r.width / 2 - tw / 2)));
    var top = r.bottom + 10;
    if (top + 180 > window.innerHeight) top = Math.max(12, r.top - 190);
    tip.style.left = left + 'px'; tip.style.top = top + 'px';
  }
  function hideGlossTip() { if (tipEl) tipEl.classList.remove('is-show'); }
  function bindTips(el) {
    el.querySelectorAll('[data-gloss]').forEach(function (t) {
      if (t.__tipBound) return; t.__tipBound = true;
      t.addEventListener('mouseenter', function () { showGlossTip(t); });
      t.addEventListener('focus', function () { showGlossTip(t); });
      t.addEventListener('mouseleave', hideGlossTip);
      t.addEventListener('blur', hideGlossTip);
      t.addEventListener('click', function () { showGlossTip(t); if (LF.toast && t.classList.contains('dg-q')) LF.toast({ type: 'info', msg: TERMS[t.getAttribute('data-gloss')].def }); });
    });
    document.addEventListener('click', function (e) {
      if (!e.target.closest || !e.target.closest('[data-gloss]')) hideGlossTip();
    }, { once: false });
  }

  /* ---------------- 入口 ---------------- */
  function render(ctx) {
    var params = ctx.params || {};
    var el = ctx.el;
    if (!params.video && !params.sample) {
      if (params.filter && /^(all|done|todo|low)$/.test(params.filter)) OV.filter = params.filter;
      if (params.sort && /^(recent|score|name)$/.test(params.sort)) OV.sort = params.sort;
      el.innerHTML = overviewHTML();
      paintOverview(ctx);
      return;
    }
    if (params.sample) { renderDetail(ctx, sampleVideo(params.sample)); return; }
    var videoId = params.video;
    findLocalVideo(videoId).then(function (video) {
      if (!video) {
        el.innerHTML = '<div class="page v31-dg"><div class="dg-empty-state"><h1>没有找到这条视频</h1><p>链接可能过期，或视频已被删除。</p><div class="dg-picker-actions"><a class="btn btn-primary" href="#/diagnose">返回诊断总览</a><a class="btn" href="#/workspace">打开我的视频</a></div></div></div>';
        return;
      }
      renderDetail(ctx, video);
    }).catch(function () {
      el.innerHTML = '<div class="page v31-dg"><div class="dg-empty-state"><h1>视频信息读取失败</h1><p>请确认本机服务已启动。</p><a class="btn btn-primary" href="#/diagnose">返回诊断总览</a></div></div>';
    });
  }

  LF.videos = { listVideos: listVideos, findLocalVideo: findLocalVideo, cache: CACHE };
  LF.pages.diagnose = { render: render, noAutoRefresh: true };
})();
