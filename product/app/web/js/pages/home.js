/* LIVEFLOW v3.0 · 首页（≤3 块：Hero / 最近视频 / 一行说明） */
(function () {
  'use strict';
  var LF = window.LF;
  var U = LF.util;

  function mode() { try { return LF.mode || {}; } catch (e) { return {}; } }
  function hasDraft() {
    try {
      var m = mode();
      if (m.getBriefStatus && m.getBriefStatus() === 'draft') return true;
      var d = m.getDraft ? m.getDraft() : null;
      if (d && d.answers && Object.keys(d.answers).length) return true;
      var raw = localStorage.getItem('lf_survey_draft_v1');
      if (raw) { var p = JSON.parse(raw); return !!(p && p.answers && Object.keys(p.answers).length); }
    } catch (e) { /* noop */ }
    return false;
  }
  function fmtDuration(sec) {
    sec = Number(sec || 0);
    if (!sec) return '';
    var m = Math.floor(sec / 60), s = Math.round(sec % 60);
    return m ? (m + ':' + (s < 10 ? '0' : '') + s) : (s + 's');
  }
  function statusOf(v) {
    var a = v.analysis || {};
    if (v.status === 'diagnosing') return { k: 'doing', t: '诊断中' };
    if (v.status === 'done' || a.status === 'done' || v.diagnosed_at) return { k: 'done', t: '已诊断' };
    if (v.status === 'new_version' || v.has_new_version) return { k: 'new', t: '有新版本待对比' };
    return { k: 'todo', t: '未诊断' };
  }
  function rowHTML(v) {
    var st = statusOf(v);
    var dur = fmtDuration(v.duration_s);
    var name = v.name || (v.path || '').split('/').pop() || '未命名视频';
    var id = encodeURIComponent(v.video_id || '');
    var idxTxt = (function () {
      var st = v.index_status || (v.index_summary && v.index_summary.status) || '';
      if (st === 'indexing') return ' · 拆解中';
      if (st === 'indexed') return ' · 索引完成';
      if (st === 'index_failed') return ' · 索引失败';
      return '';
    })();
    return '<div class="v3-video-row" data-video="' + U.esc(v.video_id || '') + '">' +
      '<div class="v3-video-thumb">' + LF.icon('play', 18) + '</div>' +
      '<div class="v3-video-main"><b>' + U.esc(name) + '</b>' +
      '<span>' + U.esc((v.project_name ? v.project_name + ' · ' : '') + (dur || '视频') + idxTxt) + '</span></div>' +
      '<span class="v3-status v3-status-' + st.k + '">' + st.t + '</span>' +
      '<a class="btn btn-sm" href="#/diagnose?video=' + id + '">诊断</a></div>';
  }
  function loadVideos() {
    if (LF.videos && LF.videos.listVideos) return LF.videos.listVideos({ limit: 3 });
    return Promise.resolve([]);
  }

  function render(ctx) {
    var draft = hasDraft();
    var el = ctx.el;
    el.innerHTML = '<div class="page v3-home" data-page="home">' +
      '<section class="v3-hero">' +
      '<div class="v3-eyebrow">' + LF.icon('spark', 14) + ' 导流短视频 · 内容诊断</div>' +
      '<h1 class="v3-hero-title">每条视频，<em>都把该讲清楚的讲清楚</em></h1>' +
      '<p class="v3-hero-sub">上传拍好的视频，看到它在「进房引导」上的表现、关键原因和最值得改的 3 件事；拍之前也可以先理清推广信息。</p>' +
      '<div class="v3-hero-actions">' +
      '<a class="btn btn-primary v3-btn-main" href="#/workspace">' + LF.icon('upload', 18) + ' 上传视频，开始诊断</a>' +
      '<a class="btn v3-btn-sub" href="#/survey">' + LF.icon('edit', 17) + (draft ? ' 继续填写推广信息' : ' 不知道怎么拍？先理清推广信息') + '</a>' +
      '</div>' +
      '<p class="v3-hero-note">' + LF.icon('check', 13) + ' 本地运行 · 素材不上传云端 · 评分用于内容诊断，不承诺成交</p>' +
      '</section>' +
      '<section class="v3-recent">' +
      '<div class="v3-recent-head"><h2>最近视频</h2><a href="#/workspace">我的视频 ' + LF.icon('arrowRight', 14) + '</a></div>' +
      '<div class="v3-recent-list" id="v3Recent"><div class="v3-recent-loading">正在读取最近的视频…</div></div>' +
      '</section>' +
      '<p class="v3-footnote">LIVEFLOW · 本地优先的内容诊断工具；不承诺转发、成交或 ROI。</p>' +
      '</div>';

    // 最近视频异步填充；无数据时给上传引导条（不作为独立"块"，保持首页 ≤3 块）
    loadVideos().then(function (videos) {
      var box = el.querySelector('#v3Recent');
      if (!box) return;
      videos = (videos || []).slice(0, 3);
      if (!videos.length) {
        box.innerHTML = '<a class="v3-upload-strip" href="#/workspace">' +
          '<span class="v3-upload-ico">' + LF.icon('upload', 20) + '</span>' +
          '<span><b>把这次要诊断的视频拖进来</b><em>支持 mp4 / 整个文件夹；上传后每条视频都能单独诊断</em></span>' +
          LF.icon('arrowRight', 18) + '</a>';
        return;
      }
      box.innerHTML = videos.map(rowHTML).join('');
    }).catch(function () {
      var box = el.querySelector('#v3Recent');
      if (box) box.innerHTML = '<a class="v3-upload-strip" href="#/workspace">' + LF.icon('upload', 20) +
        '<span><b>去「我的视频」上传视频</b><em>上传后即可逐条诊断</em></span>' + LF.icon('arrowRight', 18) + '</a>';
    });
  }

  LF.pages.home = { render: render };
})();
