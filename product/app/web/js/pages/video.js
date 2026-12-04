/* LIVEFLOW v3.2 · 视频拆解页（#/video?video=<video_id>）
 * 左：播放器 + 索引摘要；右：Tabs（时间轴/关键帧/文本/文件）；顶部：返回/诊断/删除。
 * 数据：LF.workspace.loadVideoIndex → GET /api/videos/{id}/index；文件来自项目 tree；
 * 删除：DELETE /api/videos/{id}（未就绪时给可执行提示），确认弹窗，成功后刷新缓存/列表。
 */
(function () {
  'use strict';
  var LF = window.LF;
  var U = LF.util;
  var ST = { video: null, index: null, files: [], tab: 'timeline', loading: true };

  function esc(s) { return U.esc(s == null ? '' : String(s)); }
  function attr(s) { return esc(s).replace(/"/g, '&quot;'); }
  function isProviderMode() { try { return !!(LF.mode && LF.mode.isProvider && LF.mode.isProvider()); } catch (e) { return false; } }
  function cleanText(s) {
    if (s == null) return '';
    var t = String(s);
    t = t.replace(/（内置\s*v1\s*规则模型）/g, '（内置内容评估模型）').replace(/内置\s*v1\s*规则模型/g, '内置内容评估模型')
      .replace(/v1_content_score/gi, '内容评估').replace(/\bskill\b/gi, '诊断引擎')
      .replace(/\bdecompose\b/gi, '素材拆解').replace(/\bDEI\b/g, '内容导流力')
      .replace(/\bASR\b/g, '自动转写');
    return t.trim();
  }
  function req(url, opts, timeout) {
    opts = opts || {};
    return new Promise(function (resolve, reject) {
      var xhr = new XMLHttpRequest();
      xhr.open(opts.method || 'GET', url, true);
      xhr.timeout = timeout || 20000;
      try { xhr.setRequestHeader('Accept', 'application/json'); } catch (e) { /* noop */ }
      if (opts.body) { try { xhr.setRequestHeader('Content-Type', 'application/json'); } catch (e) { /* noop */ } }
      try { if (isProviderMode()) xhr.setRequestHeader('X-Provider', '1'); } catch (e) { /* noop */ }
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
  function fmtDur(sec) {
    sec = Number(sec || 0); if (!sec) return '—';
    var m = Math.floor(sec / 60), s = Math.round(sec % 60);
    return m ? (m + ':' + (s < 10 ? '0' : '') + s) : (s + 's');
  }
  function fmtBytes(n) {
    n = Number(n || 0); if (!n) return '';
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
    return (n / 1024 / 1024).toFixed(1) + ' MB';
  }
  function videoFromList(videoId) {
    if (LF.workspace && typeof LF.workspace.videoFromList === 'function') {
      return Promise.resolve().then(function () { return LF.workspace.videoFromList(videoId); })
        .then(function (v) { return v ? norm(v) : videoFromListLocal(videoId); })
        .catch(function () { return videoFromListLocal(videoId); });
    }
    return Promise.resolve(videoFromListLocal(videoId));
  }
  function videoFromListLocal(videoId) {
    if (LF.workspace && typeof LF.workspace.getVideo === 'function') {
      try { var g = LF.workspace.getVideo(videoId); if (g) return norm(g); } catch (e) { /* noop */ }
    }
    var cache = LF.videos && LF.videos.cache && LF.videos.cache.videos;
    if (cache) {
      for (var i = 0; i < cache.length; i++) if (cache[i].video_id === videoId) return norm(cache[i]);
    }
    return req('/api/videos').then(function (d) {
      var arr = (d && d.data && (d.data.videos || d.data.items)) || [];
      for (var j = 0; j < arr.length; j++) {
        var it = arr[j];
        if (it.video_id === videoId) return norm(it);
      }
      return null;
    });
  }
  function norm(v) {
    var url = v.video_url || v.videoUrl || v.url || '';
    var path = v.path || '';
    if (!url && (v.project_id || v.projectId)) {
      url = '/api/projects/' + encodeURIComponent(v.project_id || v.projectId) + '/asset?path=' + encodeURIComponent((path.indexOf('videos/') === 0 ? '' : 'videos/') + path);
    }
    return {
      video_id: v.video_id || v.videoId,
      project_id: v.project_id || v.projectId || '',
      name: v.name || (path.split('/').pop()) || '视频',
      path: path,
      url: url,
      poster_url: v.poster_url || v.posterUrl || '',
      duration_s: v.duration_s || v.duration || null,
      index_status: v.index_status || v.indexStatus || '',
      index_summary: v.index_summary || v.indexSummary || null,
      latest_diagnosis: v.latest_diagnosis || null
    };
  }
  function loadIndex(video) {
    if (LF.workspace && typeof LF.workspace.loadVideoIndex === 'function') {
      return Promise.resolve().then(function () { return LF.workspace.loadVideoIndex(video.video_id); }).catch(function () { return null; })
        .then(function (idx) { return idx || loadIndexDirect(video); });
    }
    return loadIndexDirect(video);
  }
  function loadIndexDirect(video) {
    return req('/api/videos/' + encodeURIComponent(video.video_id) + '/index', {}, 15000).then(function (d) {
      var data = (d && d.data) || d || {};
      return data.index || data.material_index || data || null;
    }).catch(function () { return null; });
  }
  function loadMaterial(video) {
    if (!video || !video.video_id) return Promise.resolve(null);
    return req('/api/videos/' + encodeURIComponent(video.video_id) + '/material', {}, 20000).then(function (d) {
      var data = (d && d.data) || d || {};
      if (!data || (!data.timeline && !data.files && !data.video)) return null;
      return data;
    }).catch(function () { return null; });
  }
  function loadFiles(video) {
    var pid = video.project_id;
    if (!pid) return Promise.resolve([]);
    return req('/api/projects/' + encodeURIComponent(pid) + '/tree', {}, 12000).then(function (d) {
      var root = d && d.data && d.data.root;
      var out = [];
      (function walk(n) {
        if (!n) return;
        if (n.type === 'file') { out.push(n); return; }
        (n.children || []).forEach(walk);
      })(root);
      return out.filter(function (f) {
        if (!f.path) return false;
        if (f.path === video.path) return true;
        var dir = video.path.indexOf('/') >= 0 ? video.path.slice(0, video.path.lastIndexOf('/') + 1) : '';
        if (dir && f.path.indexOf(dir) === 0) return true;
        if (f.path.indexOf('analysis/') === 0) return /transcript|index|features|\.json$/i.test(f.path);
        return /(transcript|字幕|文案|index|features|keyframes)/i.test(f.name || '');
      });
    }).catch(function () { return []; });
  }
  function statusLabel(video) {
    var st = video.index_status || (video.index_summary && video.index_summary.status) || '';
    if (st === 'indexing') return '拆解中…';
    if (st === 'indexed' || st === 'done') return '索引完成';
    if (st === 'index_failed' || st === 'failed') return '索引失败';
    return '待索引';
  }
  function indexSummaryHTML(video, index) {
    var sum = (index && (index.index_summary || index.summary)) || video.index_summary || null;
    var tl = (index && (index.timeline || index.segments)) || [];
    var segN = sum && (sum.segments_n != null ? sum.segments_n : sum.segments) || tl.length;
    var kfN = 0;
    tl.forEach(function (s) { kfN += ((s.visual && s.visual.keyframes) || []).length; });
    if (!kfN && sum) kfN = sum.keyframes_n != null ? sum.keyframes_n : (sum.keyframes || 0);
    var src = (sum && (sum.transcript_source || sum.transcriptSource)) || '';
    var srcLabel = /asr/i.test(src) ? '自动转写' : (src === 'sidecar' ? '字幕/文案' : (src ? src : '暂无口播文本'));
    var chars = sum && (sum.transcript_chars || sum.transcriptChars);
    return '<div class="vd-index-card"><div class="vd-index-head"><b>素材索引</b><span class="vd-idx-state vd-idx-' + esc(video.index_status || 'pending') + '">' + esc(statusLabel(video)) + '</span></div>' +
      '<div class="vd-index-grid">' +
      '<span><b>' + esc(segN || 0) + '</b>时间轴分段</span>' +
      '<span><b>' + esc(kfN || 0) + '</b>关键帧</span>' +
      '<span><b>' + esc(srcLabel) + '</b>文本来源</span>' +
      '<span><b>' + esc(chars != null ? chars : '—') + '</b>口播字数</span></div>' +
      (video.index_status === 'indexing' || !index ? '<p class="vd-index-note">' + (video.index_status === 'indexing' ? '正在自动拆解画面与口播（首次约 30–120 秒），完成后本页刷新。' : '素材索引尚未生成；上传后会自动整理，也可到诊断页重新索引。') + '</p>' : '') +
      '</div>';
  }
  function missingTip(stage) {
    var tips = {
      hook: '补拍开头 0–5 秒：第一句先点名目标人群或问题（如「油皮姐妹夏天脱妆？」），再报产品；让人一听就知道跟自己有关。',
      product: '补拍产品介绍：在开头之后先说产品名 + 核心卖点 + 适合谁，再给一个能验证效果的画面。',
      mechanism: '补说福利机制：明确价格/赠品/活动时间和算式，例如「拍一发二，算下来一件不到 30」。',
      cta: '补拍结尾 3–5 秒进房引导：时间 + 动作 + 利益，例如「今晚 8 点，点左下角进直播间，报『视频』再加赠」。'
    };
    return tips[stage.id] || ('补拍「' + stage.label + '」阶段，让观众更容易理解和行动。');
  }
  function stagesHTML(stages) {
    if (!stages || !stages.timeline.length) {
      return '<div class="vd-empty">还没有时间轴分段：素材索引完成后会按「钩子 / 产品介绍 / 福利机制 / 进房引导」四阶段展示。</div>';
    }
    var cov = stages.coverage;
    return '<div class="vs-wrap">' +
      '<div class="vs-coverage"><b>覆盖 ' + esc(cov.coverage_pct) + '%</b><span>已覆盖 ' + esc(cov.covered_s) + 's / 全长 ' + esc(cov.duration_s) + 's · ' + esc(cov.segments_n) + ' 段时间轴</span>' +
      (cov.gaps && cov.gaps.length ? '<span class="vs-gap">缺口 ' + esc(cov.gaps.map(function (g) { var a = Array.isArray(g) ? g[0] : g.start; var b = Array.isArray(g) ? g[1] : g.end; return Math.round(Number(a) * 10) / 10 + '–' + Math.round(Number(b) * 10) / 10 + 's'; }).join('、')) + '（已自动补齐）</span>' : '<span class="vs-ok">首尾闭合</span>') + '</div>' +
      stages.stages.map(function (st) {
        if (!st.present) {
          return '<article class="vs-stage is-missing" data-stage="' + esc(st.id) + '">' +
            '<header class="vs-stage-head"><span class="vs-order">' + st.order + '</span><b>' + esc(st.label) + '</b>' +
            '<span class="vs-missing-chip">本片缺少 ' + esc(st.label) + ' 阶段</span></header>' +
            '<p class="vs-missing-tip">' + esc(missingTip(st)) + '</p></article>';
        }
        var segs = (st.segments || []);
        return '<article class="vs-stage" data-stage="' + esc(st.id) + '">' +
          '<header class="vs-stage-head"><span class="vs-order">' + st.order + '</span><b>' + esc(st.label) + '</b>' +
          '<span class="vs-stage-time">' + esc(Math.round(st.start * 10) / 10 + '–' + Math.round(st.end * 10) / 10 + 's') + '</span>' +
          (st.estimated ? '<span class="vs-est">含自动补齐</span>' : '') + '</header>' +
          '<p class="vs-stage-summary">' + esc(st.summary) + '</p>' +
          '<div class="vs-seg-list">' + segs.map(function (sg) {
            var t = LF.timeline.textOf(sg);
            var v = LF.timeline.visualOf(sg);
            var kfN = ((sg.visual && sg.visual.keyframes) || []).length;
            return '<button type="button" class="vs-seg-row" data-seek="' + LF.timeline.clamp(sg.start, stages.duration) + '">' +
              '<span class="vs-seg-time">' + esc((Math.round((sg.display_start != null ? sg.display_start : sg.start) * 10) / 10) + '–' + (Math.round((sg.display_end != null ? sg.display_end : sg.end) * 10) / 10) + 's') + (sg.crossed5 ? ' · 跨 5s' : '') + '</span>' +
              '<span class="vs-seg-quote">' + esc(t || '（本段无口播）') + '</span>' +
              '<span class="vs-seg-visual">' + esc(v || '（画面未识别）') + '</span>' +
              '<span class="vs-seg-kf">' + (kfN ? kfN + ' 帧' : '') + '</span></button>';
          }).join('') + '</div></article>';
      }).join('') + '</div>';
  }
  function keyframesHTML(index, video) {
    var frames = [];
    var tl = (index && (index.timeline || index.segments)) || [];
    tl.forEach(function (s) { ((s.visual && s.visual.keyframes) || []).forEach(function (k) { frames.push({ t: Number(k.t || 0), url: k.url || k.src }); }); });
    if (!frames.length && video.poster_url) frames.push({ t: 0, url: video.poster_url });
    if (!frames.length) return '<div class="vd-empty">还没有关键帧：索引完成后会展示每个时间段的代表画面。</div>';
    return '<div class="vd-kf-grid">' + frames.slice(0, 60).map(function (f) {
      var ft = LF.timeline ? LF.timeline.clamp(f.t, (ST.stages && ST.stages.duration) || ST.video.duration_s) : f.t;
      return '<button type="button" class="vd-kf" data-seek="' + ft + '"><img src="' + attr(f.url) + '" alt="" loading="lazy"><span>' + ft.toFixed(1) + 's</span></button>';
    }).join('') + '</div>';
  }
  function textHTML(index, video) {
    var tl = (index && (index.timeline || index.segments)) || [];
    var matTr = ST.material && ST.material.transcript;
    var all = matTr && matTr.text ? [String(matTr.text)] : tl.map(function (s) { return (LF.timeline ? LF.timeline.textOf(s) : '').trim(); }).filter(Boolean);
    if (!all.length) return '<div class="vd-empty">暂无口播文本。上传时可同目录附 .txt/.srt；或完成后自动转写。</div>';
    return '<div class="vd-text-toolbar"><button class="btn btn-sm" type="button" data-copy-text>复制全文</button><span>' + esc(all.join(' ').length) + ' 字 · ' + all.length + ' 段</span></div>' +
      '<div class="vd-text-list">' + tl.map(function (s) {
        var t = (LF.timeline ? LF.timeline.textOf(s) : '').trim();
        if (!t) return '';
        var st = LF.timeline ? LF.timeline.clamp(s.start, (ST.stages && ST.stages.duration) || ST.video.duration_s) : Number(s.start || 0);
        return '<div class="vd-text-row" data-seek="' + st + '"><span>' + esc(((s.start || 0) + '–' + (s.end || 0) + 's')) + '</span><p>' + esc(cleanText(t)) + '</p></div>';
      }).join('') + '</div>';
  }
  function filesHTML(files, video, index) {
    if (ST.material && ST.material.files && ST.material.files.length) files = ST.material.files;
    var rows = (files || []).map(function (f) {
      return '<div class="vd-file-row"><span class="vd-file-kind">' + esc((f.ext || '').replace('.', '').toUpperCase() || '文件') + '</span>' +
        '<b>' + esc(f.path) + '</b><span>' + esc(fmtBytes(f.size)) + '</span>' +
        (f.url ? '<a class="btn btn-sm" href="' + attr(f.url) + '" target="_blank" rel="noopener">打开</a>' : '') + '</div>';
    }).join('');
    if (!rows && video.url) rows = '<div class="vd-file-row"><span class="vd-file-kind">视频</span><b>' + esc(video.path || video.name) + '</b><span></span><a class="btn btn-sm" href="' + attr(video.url) + '" target="_blank" rel="noopener">打开</a></div>';
    if (!rows) rows = '<div class="vd-empty">暂无文件信息。</div>';
    return '<div class="vd-file-list">' + rows + '</div>' +
      '<p class="vd-file-note">原始视频、文案/字幕、关键帧与索引文件都在「我的视频 / 本机数据」里；不会上传云端。</p>';
  }

  var UX_STAGES = ['读取视频', '解析画面', '识别口播', '建立时间轴', '关联关键帧'];
  function progressHTML(title, pct, stageIdx, note) {
    pct = Math.max(0, Math.min(100, Math.round(Number(pct) || 0)));
    stageIdx = Math.max(0, Math.min(UX_STAGES.length - 1, Number(stageIdx) || 0));
    return '<div class="ux-progress" id="uxProgress" data-state="running">' +
      '<div class="ux-progress-head"><b>' + esc(title || '正在拆解素材') + '</b><span class="ux-pct">' + pct + '%</span></div>' +
      '<div class="ux-bar"><i class="ux-fill" style="width:' + pct + '%"></i></div>' +
      '<div class="ux-steps">' + UX_STAGES.map(function (name, i) {
        return '<span class="ux-step' + (i < stageIdx ? ' is-done' : (i === stageIdx ? ' is-on' : '')) + '"><i></i>' + esc(name) + '</span>';
      }).join('') + '</div>' +
      '<p class="ux-note" id="uxNote">' + esc(note || '正在读取视频与素材索引，完成后自动进入四阶段拆解…') + '</p></div>';
  }
  function stopSkeletonProgress() {
    if (ST.loadingTimer) { clearInterval(ST.loadingTimer); ST.loadingTimer = null; }
  }
  function startSkeletonProgress(el) {
    stopSkeletonProgress();
    var pct = 8, stage = 0;
    ST.loadingTimer = setInterval(function () {
      if (!document.body.contains(el) || !el.querySelector('#vdProgressWrap') || !el.querySelector('.vd-skeleton')) {
        stopSkeletonProgress(); return;
      }
      pct = Math.min(34, pct + 1);
      stage = pct > 24 ? 3 : (pct > 18 ? 2 : (pct > 12 ? 1 : 0));
      var prog = el.querySelector('#uxProgress');
      if (!prog) return;
      var pctEl = prog.querySelector('.ux-pct'); if (pctEl) pctEl.textContent = pct + '%';
      var fill = prog.querySelector('.ux-fill'); if (fill) fill.style.width = pct + '%';
      var steps = prog.querySelectorAll('.ux-step');
      for (var i = 0; i < steps.length; i++) {
        steps[i].classList.toggle('is-done', i < stage);
        steps[i].classList.toggle('is-on', i === stage);
      }
    }, 420);
  }
  function skeletonHTML() {
    return '<div class="page v32-video vd-skeleton" data-page="video">' +
      '<header class="vd-head vd-skel-head"><span class="vd-skel-back"></span><div class="vd-head-main"><span class="vd-skel-title"></span><span class="vd-skel-sub"></span></div><span class="vd-skel-actions"></span></header>' +
      '<div class="vd-grid">' +
      '<section class="vd-left"><div class="vd-player-wrap vd-skel-player"></div>' +
      '<div class="vd-index-card vd-skel-lines"><span></span><span></span><span></span></div></section>' +
      '<section class="vd-right"><div id="vdProgressWrap">' + progressHTML('正在拆解素材', 8, 0) + '</div>' +
      '<div class="vd-tabs vd-skel-tabs"><span></span><span></span><span></span><span></span></div>' +
      '<div class="vd-tab-body vd-skel-body"><span></span><span></span><span></span><span></span></div></section>' +
      '</div></div>';
  }
  function headMetaHTML(v) {
    if (!v) return '';
    return esc(fmtDur(v.duration_s)) + ' · ' + esc(statusLabel(v)) +
      (ST.stages ? ' · 覆盖 ' + esc(ST.stages.coverage.coverage_pct) + '%（' + esc(ST.stages.coverage.covered_s) + '/' + esc(ST.stages.coverage.duration_s) + 's）· ' + esc(ST.stages.present_count) + '/4 阶段' : '') +
      (v.path ? ' · ' + esc(v.path) : '');
  }
  function indexFromPayload(d) {
    var data = (d && d.data) || d || {};
    return data.index || data.material_index || data || null;
  }
  function isIndexingStatus(video, index) {
    var st = (index && (index.index_status || index.status)) || (ST.material && (ST.material.index_status || (ST.material.index && ST.material.index.status))) || (video && (video.index_status || video.indexStatus)) || '';
    if (/indexing|running|pending|queued|拆解中/i.test(st)) return true;
    return false;
  }
  function buildStagesFrom(index, duration) {
    var canonical = (index && (index.index || index)) || {};
    var tl = (index && (index.timeline || index.segments)) || canonical.timeline || [];
    var raw = (index && index.stages) || canonical.stages || null;
    var built = LF.timeline ? LF.timeline.buildStages(tl, Number(duration) || Number(canonical.duration_s) || 0, raw) : null;
    if (built && canonical.coverage) built.coverage = canonical.coverage;
    return built;
  }
  function updatePagePartial(el) {
    var head = el.querySelector('#vdHeadMeta'); if (head) head.innerHTML = headMetaHTML(ST.video);
    var card = el.querySelector('#vdIndexCardWrap'); if (card) card.innerHTML = indexSummaryHTML(ST.video, ST.index);
    var prog = el.querySelector('#vdProgressWrap');
    if (prog) {
      if (ST.indexing) prog.innerHTML = progressHTML('正在拆解素材', ST.pollPct || 35, ST.pollStage || 2, '画面/口播/时间轴生成中，本页会自动刷新，不需要刷新浏览器。');
      else if (ST.pollDone) prog.innerHTML = '<div class="ux-progress is-done" id="uxProgress" data-state="done"><div class="ux-progress-head"><b>拆解完成 · 四阶段已就绪</b><span class="ux-pct">100%</span></div><div class="ux-bar"><i class="ux-fill" style="width:100%"></i></div><p class="ux-note">已覆盖 ' + esc(ST.stages ? ST.stages.coverage.coverage_pct : 100) + '%，可查看时间轴/关键帧/文本。</p></div>';
      else prog.innerHTML = '';
    }
    if (ST.tab === 'timeline') {
      var body = el.querySelector('#vdTabBody');
      if (body) { body.innerHTML = stagesHTML(ST.stages); bindTab(el); }
    } else if (ST.tab === 'keyframes') {
      var kb = el.querySelector('#vdTabBody'); if (kb) { kb.innerHTML = keyframesHTML(ST.index, ST.video); bindTab(el); }
    }
  }
  function stopIndexPoll() { if (ST.pollTimer) { clearTimeout(ST.pollTimer); ST.pollTimer = null; } }
  function startIndexPoll(el, ctx) {
    stopIndexPoll();
    var started = Date.now();
    ST.pollDone = false;
    function tick() {
      if (!document.body.contains(el) || !el.querySelector('#vdVideo')) { stopIndexPoll(); return; }
      var elapsed = Date.now() - started;
      ST.pollPct = Math.min(92, 30 + Math.round(elapsed / 1000) * 4);
      ST.pollStage = ST.pollPct > 75 ? 4 : (ST.pollPct > 55 ? 3 : 2);
      if (ST.indexing) updatePagePartial(el);
      req('/api/videos/' + encodeURIComponent(ST.video.video_id) + '/index', {}, 12000).then(function (d) {
        var idx = d ? indexFromPayload(d) : null;
        if (idx && ((idx.timeline || idx.segments || []).length)) {
          ST.material = ST.material || {};
          ST.material.index = idx;
          ST.index = idx;
          ST.stages = buildStagesFrom(idx, ST.video.duration_s);
          if (ST.stages) { ST.video.duration_s = ST.video.duration_s || ST.stages.duration; }
          ST.indexing = isIndexingStatus(ST.video, idx) && !(ST.stages && ST.stages.timeline.length);
          if (!ST.indexing) { ST.pollDone = true; ST.video.index_status = 'indexed'; stopIndexPoll(); updatePagePartial(el); return; }
        }
        ST.pollPct = Math.max(ST.pollPct, 55);
        updatePagePartial(el);
        schedule();
      }).catch(function () {
        if (elapsed > 120000) {
          ST.indexing = false; ST.pollDone = false; stopIndexPoll();
          var prog = el.querySelector('#vdProgressWrap');
          if (prog) prog.innerHTML = '<div class="ux-progress is-error" id="uxProgress" data-state="error"><div class="ux-progress-head"><b>拆解时间较长</b><span class="ux-pct">—</span></div><p class="ux-note">可先返回我的视频，稍后再进入；或点下方重试。</p><button class="btn btn-sm" type="button" data-retry-render>重试</button></div>';
          var rb = el.querySelector('[data-retry-render]');
          if (rb) rb.addEventListener('click', function () { render(ctx); });
          return;
        }
        ST.pollPct = Math.min(70, (ST.pollPct || 30) + 3);
        updatePagePartial(el);
        schedule();
      });
    }
    function schedule() { stopIndexPoll(); ST.pollTimer = setTimeout(tick, 1800); }
    schedule();
  }
  function loadingOrApplyMaterial(video) {
    return loadMaterial(video).then(function (mat) {
      if (!mat) return null;
      ST.material = mat;
      var canon = mat.index || mat;
      var matVideo = mat.video || {};
      ST.video = norm(Object.assign({}, video, matVideo, {
        video_url: matVideo.video_url || video.url,
        poster_url: matVideo.poster_url || video.poster_url,
        index_status: matVideo.index_status || (canon.index_status || canon.status) || video.index_status
      }));
      ST.index = { timeline: mat.timeline || canon.timeline || [], index_summary: mat.index_summary || canon.summary || null, transcript: mat.transcript || null, stages: canon.stages || null };
      ST.files = mat.files || [];
      ST.stages = LF.timeline.buildStages(ST.index.timeline, Number(ST.video.duration_s) || Number(canon.duration_s) || 0, canon.stages || null);
      if (ST.stages && canon.coverage) ST.stages.coverage = canon.coverage;
      if (ST.stages && (canon.missing_stages || []).length) ST.stages.missing_stages = canon.missing_stages;
      if (ST.stages) ST.video.duration_s = ST.video.duration_s || ST.stages.duration;
      ST.indexing = isIndexingStatus(ST.video, ST.index) || !(ST.index.timeline && ST.index.timeline.length);
      return mat;
    }).catch(function () { return null; });
  }
  function pageMetaForHTML(v) {
    return esc(fmtDur(v.duration_s)) + ' · ' + esc(statusLabel(v)) +
      (ST.stages ? ' · 覆盖 ' + esc(ST.stages.coverage.coverage_pct) + '%（' + esc(ST.stages.coverage.covered_s) + '/' + esc(ST.stages.coverage.duration_s) + 's）· ' + esc(ST.stages.present_count) + '/4 阶段' : '') +
      (v.path ? ' · ' + esc(v.path) : '');
  }

  function pageHTML() {
    var v = ST.video;
    return '<div class="page v32-video" data-page="video">' +
      '<header class="vd-head"><a class="vd-back" href="#/workspace">' + LF.icon('arrowLeft', 16) + ' 我的视频</a>' +
      '<div class="vd-head-main"><h1>' + esc(v.name) + '</h1><p id="vdHeadMeta">' + pageMetaForHTML(v) + '</p></div>' +
      '<div class="vd-actions"><button class="btn btn-sm" type="button" data-play>' + LF.icon('play', 15) + ' 播放</button>' +
      '<a class="btn btn-sm" href="#/diagnose?video=' + encodeURIComponent(v.video_id) + '">' + LF.icon('analyze', 15) + ' 诊断</a>' +
      '<button class="btn btn-sm btn-danger" type="button" data-delete>' + LF.icon('trash', 15) + ' 删除</button></div></header>' +
      '<div class="vd-grid">' +
      '<section class="vd-left"><div class="vd-player-wrap"><video id="vdVideo" controls playsinline preload="metadata" poster="' + attr(v.poster_url || '') + '" src="' + attr(v.url) + '"></video>' +
      '<div class="vd-player-error" id="vdPlayerError" hidden><b>视频加载失败</b><span>可重试或检查文件是否被移动</span><button class="btn btn-sm" type="button" id="vdRetry">重试播放</button></div></div>' +
      '<div id="vdIndexCardWrap">' + indexSummaryHTML(v, ST.index) + '</div></section>' +
      '<section class="vd-right"><div id="vdProgressWrap">' + (ST.indexing ? progressHTML('正在拆解素材', ST.pollPct || 30, ST.pollStage || 2) : '') + '</div>' +
      '<div class="vd-tabs" role="tablist">' +
      [['timeline', '四阶段'], ['keyframes', '关键帧'], ['text', '文本'], ['files', '文件']].map(function (t) {
        return '<button type="button" role="tab" class="vd-tab' + (ST.tab === t[0] ? ' is-on' : '') + '" data-tab="' + t[0] + '" aria-selected="' + (ST.tab === t[0]) + '">' + t[1] + '</button>';
      }).join('') + '</div><div class="vd-tab-body" id="vdTabBody"></div></section>' +
      '</div></div>';
  }
  function paintTab(el) {
    var body = el.querySelector('#vdTabBody');
    if (!body) return;
    if (ST.tab === 'timeline') body.innerHTML = stagesHTML(ST.stages);
    else if (ST.tab === 'keyframes') body.innerHTML = keyframesHTML(ST.index, ST.video);
    else if (ST.tab === 'text') body.innerHTML = textHTML(ST.index, ST.video);
    else body.innerHTML = filesHTML(ST.files, ST.video, ST.index);
  }
  function bind(el, ctx) {
    var v = el.querySelector('#vdVideo');
    var err = el.querySelector('#vdPlayerError');
    if (v) {
      v.addEventListener('error', function () { if (err) err.hidden = false; });
      v.addEventListener('loadedmetadata', function () { if (err) err.hidden = true; });
    }
    var retry = el.querySelector('#vdRetry');
    if (retry) retry.addEventListener('click', function () {
      if (!v) return; if (err) err.hidden = true;
      var src = v.getAttribute('src'); v.setAttribute('src', ''); setTimeout(function () { v.setAttribute('src', src); v.load(); }, 60);
    });
    var play = el.querySelector('[data-play]');
    if (play) play.addEventListener('click', function () { try { v && v.play(); v && v.scrollIntoView({ block: 'center' }); } catch (e) { /* noop */ } });
    el.querySelectorAll('[data-tab]').forEach(function (b) {
      b.addEventListener('click', function () {
        ST.tab = b.getAttribute('data-tab');
        el.querySelectorAll('[data-tab]').forEach(function (x) { x.classList.toggle('is-on', x === b); x.setAttribute('aria-selected', x === b ? 'true' : 'false'); });
        paintTab(el);
        bindTab(el);
      });
    });
    bindTab(el);
    var pnl = ctx && ctx.params && ctx.params.panel;
    if (pnl === 'missing') setTimeout(function () { var x = el.querySelector('.vs-stage.is-missing'); if (x) x.scrollIntoView({ block: 'center' }); }, 300);
    if (pnl === 'stage' && ST.stages) setTimeout(function () { var x = el.querySelectorAll('.vs-stage')[Number(ctx.params.stage || 0) || 0]; if (x) x.scrollIntoView({ block: 'center' }); }, 300);
    var del = el.querySelector('[data-delete]');
    if (del) del.addEventListener('click', function () { confirmDelete(el, ctx); });
  }
  function bindTab(el) {
    var v = el.querySelector('#vdVideo');
    var dur = (ST.stages && ST.stages.duration) || Number(ST.video.duration_s) || 0;
    LF.timeline.bindSeek(el, v, dur, function (target, btn, info) {
      var label = el.querySelector('#vdSeekNote');
      if (!label) {
        label = document.createElement('div');
        label.id = 'vdSeekNote'; label.className = 'vd-seek-note';
        var body = el.querySelector('#vdTabBody'); if (body) body.parentNode.insertBefore(label, body);
      }
      label.textContent = '已跳到 ' + Math.round(target * 10) / 10 + ' 秒' + (info && info.clamped ? '（原值已按视频时长校正）' : '');
    });
    var copy = el.querySelector('[data-copy-text]');
    if (copy) copy.addEventListener('click', function () {
      var text = Array.prototype.map.call(el.querySelectorAll('.vd-text-row p'), function (p) { return p.textContent; }).join('\n');
      try { navigator.clipboard.writeText(text); } catch (e) { /* noop */ }
      if (LF.toast) LF.toast({ type: 'ok', msg: '口播全文已复制' });
    });
  }
  function confirmDelete(el, ctx) {
    var v = ST.video;
    LF.modal.open({
      title: '删除这条视频？',
      sub: '删除后不可恢复；诊断记录与素材索引会一起移除',
      icon: 'trash',
      body: '<div class="vd-del-body"><p><b>' + esc(v.name) + '</b>（' + esc(fmtDur(v.duration_s)) + '）</p>' +
        '<p class="hint">会删除：视频文件、拆解索引、诊断记录。原始素材不建议删除后可重新上传。</p></div>',
      footer: '<button class="btn" type="button" data-close="1">取消</button>' +
        '<button class="btn btn-danger" type="button" data-confirm-delete>确认删除</button>',
      onMount: function (wrap, close) {
        var btn = wrap.querySelector('[data-confirm-delete]');
        btn.addEventListener('click', function () {
          btn.disabled = true; btn.textContent = '正在删除…';
          var delPromise = (LF.workspace && typeof LF.workspace.deleteVideo === 'function')
            ? Promise.resolve().then(function () { return LF.workspace.deleteVideo(v.video_id); })
            : Promise.resolve(req('/api/videos/' + encodeURIComponent(v.video_id), { method: 'DELETE' }, 30000));
          delPromise.then(function (res) {
            if (res === false) { throw { status: 0, data: { code: 'DELETE_NOT_DONE' } }; }
            close();
            try { if (LF.videos && LF.videos.cache) { LF.videos.cache.videos = null; LF.videos.cache.loading = null; } } catch (e) { /* noop */ }
            try {
              if (LF.workspace && LF.workspace.refreshVideos) {
                Promise.resolve().then(function () { return LF.workspace.refreshVideos(); }).catch(function () { /* list refresh optional */ });
              }
            } catch (e) { /* noop */ }
            if (LF.toast) LF.toast({ type: 'ok', title: '已删除', msg: '视频与诊断记录已移除' });
            setTimeout(function () { location.hash = '#/workspace'; }, 350);
          }).catch(function (err) {
            btn.disabled = false; btn.textContent = '确认删除';
            var msg = '删除失败，请稍后重试';
            var d = err && err.data;
            if (d && d.code === 'VIDEO_NOT_FOUND') msg = '这条视频已被删除或不存在';
            else if (err && err.status === 404) msg = '删除接口还未就绪，请稍后重试或更新本机服务';
            else if (err && err.status === 405) msg = '当前服务不支持删除，请更新本机服务';
            if (LF.toast) LF.toast({ type: 'warn', title: '没有删除成功', msg: msg });
          });
        });
      }
    });
  }

  function renderPageOnce(el, ctx) {
    if (ST._rendered) return;
    ST._rendered = true;
    stopSkeletonProgress();
    el.innerHTML = pageHTML();
    try { var body = el.querySelector('#vdTabBody'); if (body) paintTab(el); } catch (e0) { /* noop */ }
    try { bind(el, ctx); } catch (e1) { /* noop */ }
  }
  function renderErrorPage(el, ctx, msg) {
    stopSkeletonProgress();
    stopIndexPoll();
    el.innerHTML = '<div class="page v32-video"><div class="vd-empty-page"><h1>读取失败</h1><p>' + esc(msg || '请确认本机服务已启动，或稍后重试。') + '</p>' +
      '<div class="vd-empty-actions"><button class="btn btn-primary" type="button" data-retry-render>重试</button><a class="btn" href="#/workspace">打开我的视频</a></div></div></div>';
    var b = el.querySelector('[data-retry-render]');
    if (b) b.addEventListener('click', function () { render(ctx); });
  }
  function render(ctx) {
    var params = ctx.params || {};
    var el = ctx.el;
    var videoId = params.video || '';
    if (!videoId) {
      el.innerHTML = '<div class="page v32-video"><div class="vd-empty-page"><h1>选择一条视频查看拆解</h1><p>从「我的视频」点任意视频行进入拆解页；也可以回诊断总览。</p><div class="vd-empty-actions"><a class="btn btn-primary" href="#/workspace">打开我的视频</a><a class="btn" href="#/diagnose">诊断总览</a></div></div></div>';
      return;
    }
    stopIndexPoll();
    stopSkeletonProgress();
    ST = { video: null, index: null, files: [], tab: 'timeline', loading: true, material: null, stages: null, indexing: false, pollPct: 0, pollStage: 0, pollTimer: null, pollDone: false, _rendered: false, loadingTimer: null };
    ST.tab = params.tab && /^(timeline|keyframes|text|files)$/.test(params.tab) ? params.tab : 'timeline';
    el.innerHTML = skeletonHTML();
    startSkeletonProgress(el);
    Promise.resolve(videoFromList(videoId)).then(function (video) {
      if (!video) {
        el.innerHTML = '<div class="page v32-video"><div class="vd-empty-page"><h1>没有找到这条视频</h1><p>链接可能过期，或视频已被删除。</p><div class="vd-empty-actions"><a class="btn btn-primary" href="#/workspace">打开我的视频</a><a class="btn" href="#/diagnose">诊断总览</a></div></div></div>';
        return;
      }
      ST.video = video;
      ST.indexing = isIndexingStatus(video, null);
      return loadingOrApplyMaterial(video).then(function () {
        if (!ST._rendered) {
          if (!ST.stages && ST.indexing) {
            ST.pollPct = 32; ST.pollStage = 2;
          }
          renderPageOnce(el, ctx);
        }
        if (ST.indexing) startIndexPoll(el, ctx);
      });
    }).catch(function (err) {
      renderErrorPage(el, ctx, err && err.message ? err.message : '读取超时或服务暂不可用，请重试。');
    });
  }

  LF.pages.video = { render: render, noAutoRefresh: true };
})();
