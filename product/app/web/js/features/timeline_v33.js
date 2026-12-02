/* LIVEFLOW v3.3 · 统一时间轴/四阶段/覆盖率/seek 校验
 * 唯一数据源：index.timeline（后端 material_index）。供 #/video 与 #/diagnose 共用。
 */
(function () {
  'use strict';
  var LF = (window.LF = window.LF || {});
  var STAGES = [
    { id: 'hook', order: 1, label: '钩子', hint: '开头 5 秒 / 第一句', color: '#A85C6B' },
    { id: 'product', order: 2, label: '产品介绍', hint: '产品/成分/妆效/适合谁', color: '#C9A46E' },
    { id: 'mechanism', order: 3, label: '福利机制', hint: '价格/赠品/优惠/活动', color: '#8B7BAE' },
    { id: 'cta', order: 4, label: '进房引导', hint: '结尾进直播间动作', color: '#4E6B59' }
  ];
  var MECH = /下单|送|赠|到手|优惠|券|活动|买一送|福利|机制|价格|拍一发|立减|折扣|直播间价|满减|赠品|秒杀/;
  var CTA = /直播间|进房|点击|左下角|赶紧|预约|关注|点进来|冲|上车|来我直播间|拍下|下单/;

  function num(v, fb) { v = Number(v); return isFinite(v) ? v : (fb || 0); }
  function clamp(t, duration) {
    t = Number(t);
    if (!isFinite(t) || t < 0) t = 0;
    duration = Number(duration) || 0;
    if (duration > 0 && t > duration) t = Math.max(0, duration - 0.1);
    return Math.round(t * 100) / 100;
  }
  function textOf(seg) {
    var t = seg && seg.transcript;
    if (!t) return '';
    return String(typeof t === 'string' ? t : (t.text || '')).trim();
  }
  function visualOf(seg) {
    var v = (seg && seg.visual) || {};
    return String(v.summary || v.action || '').trim();
  }
  function segStage(seg, idx, total, duration) {
    var hinted = String((seg && (seg.stage || seg.stage_id || seg.role)) || '').toLowerCase();
    if (/hook/.test(hinted)) return 'hook';
    if (/cta|进房/.test(hinted)) return 'cta';
    if (/mechanism|机制|权益/.test(hinted)) return 'mechanism';
    if (/product|proof|产品|证明/.test(hinted)) return 'product';
    var t = textOf(seg), start = num(seg.start), end = num(seg.end);
    if (idx === 0 || (start < 5 && idx < 2)) return 'hook';
    if (idx >= total - 2 && CTA.test(t)) return 'cta';
    if (CTA.test(t) && end >= duration - 3) return 'cta';
    if (MECH.test(t)) return 'mechanism';
    return 'product';
  }
  function normalizeTimeline(rawTimeline, duration) {
    var tl = (rawTimeline || []).slice().map(function (s, i) {
      return {
        id: s.id || ('seg_' + (i + 1)),
        start: num(s.start), end: num(s.end, num(s.start) + 1),
        stage: s.stage || '', stage_label: s.stage_label || '',
        role: s.role || '', role_label: s.role_label || '',
        transcript: s.transcript, visual: s.visual || {},
        summary: s.summary || '', tags: s.tags || [], estimated: !!s.estimated,
        quality: s.quality || {}
      };
    }).filter(function (s) { return s.end > s.start || s.end === s.start; });
    tl.sort(function (a, b) { return a.start - b.start; });
    // 首尾覆盖 + 空洞补 estimated 段
    var dur = Number(duration) || (tl.length ? tl[tl.length - 1].end : 0);
    var out = [];
    if (!tl.length) return { timeline: [], duration: dur, estimated: [] };
    if (tl[0].start > 0.01) {
      out.push({ id: 'seg_gap_0', start: 0, end: Math.max(0.05, Math.min(tl[0].start, dur)), transcript: { text: textOf(tl[0]) }, visual: { summary: '' }, summary: '自动补齐：开头无独立分段', estimated: true, stage: 'hook', tags: ['estimated'] });
    }
    tl.forEach(function (s) {
      var prev = out[out.length - 1];
      if (prev && s.start - prev.end > 0.05) {
        out.push({ id: 'seg_gap_' + out.length, start: prev.end, end: Math.min(s.start, dur), transcript: { text: textOf(s) }, visual: { summary: '' }, summary: '自动补齐空档', estimated: true, stage: segStage(s, out.length, tl.length + 2, dur), tags: ['estimated'] });
      }
      if (out.length && Math.abs(s.start - out[out.length - 1].start) < 0.001) return; // 去重
      out.push(s);
    });
    if (dur > 0) {
      var last = out[out.length - 1];
      if (last.end < dur - 0.01) {
        out.push({ id: 'seg_tail', start: last.end, end: dur, transcript: { text: '' }, visual: { summary: '' }, summary: '自动补齐：结尾无独立分段', estimated: true, stage: 'cta', tags: ['estimated'] });
      }
      // 夹到 duration
      out = out.map(function (s) { return Object.assign({}, s, { start: clamp(s.start, dur), end: clamp(s.end, dur) }); });
    }
    return { timeline: out, duration: dur, estimated: out.filter(function (s) { return s.estimated; }) };
  }
  function coverageOf(timeline, duration) {
    var dur = Number(duration) || 0;
    if (!dur) return { duration_s: 0, covered_s: 0, coverage_pct: 0, gaps: [], segments_n: (timeline || []).length };
    var iv = (timeline || []).map(function (s) { return [clamp(s.start, dur), clamp(s.end, dur)]; }).filter(function (x) { return x[1] > x[0]; });
    iv.sort(function (a, b) { return a[0] - b[0]; });
    var merged = [];
    iv.forEach(function (x) {
      var last = merged[merged.length - 1];
      if (last && x[0] <= last[1] + 0.05) last[1] = Math.max(last[1], x[1]);
      else merged.push([x[0], x[1]]);
    });
    var covered = 0;
    merged.forEach(function (x) { covered += Math.max(0, x[1] - x[0]); });
    var gaps = [];
    var cursor = 0;
    merged.forEach(function (x) {
      if (x[0] > cursor + 0.05) gaps.push([cursor, x[0]]);
      cursor = Math.max(cursor, x[1]);
    });
    if (cursor < dur - 0.05) gaps.push([cursor, dur]);
    return { duration_s: Math.round(dur * 10) / 10, covered_s: Math.round(covered * 10) / 10, coverage_pct: Math.min(100, Math.round(covered / dur * 1000) / 10), gaps: gaps, segments_n: (timeline || []).length };
  }
  function buildStages(rawTimeline, duration, rawStages) {
    var norm = normalizeTimeline(rawTimeline, duration);
    var tl = norm.timeline, dur = norm.duration || Number(duration) || 0;
    var byStage = { hook: [], product: [], mechanism: [], cta: [] };
    tl.forEach(function (s, i) {
      var key = s.stage ? (String(s.stage).toLowerCase()) : segStage(s, i, tl.length, dur);
      if (key === 'proof') key = 'product';
      // 钩子严格限制在开头 5 秒：超过 5 秒的段落重新按内容归类
      if (key === 'hook' && num(s.start) >= 5) {
        var t = textOf(s);
        key = CTA.test(t) ? 'cta' : (MECH.test(t) ? 'mechanism' : 'product');
      }
      if (!byStage[key]) key = 'product';
      s.stage = key;
      // 时间轴钩子段自动裁剪到 0–≤5s（文字保留第一句完整内容）
      if (key === 'hook') {
        s.display_start = num(s.start);
        s.display_end = Math.min(5, dur || 5);
        s.crossed5 = num(s.end) > 5;
      } else {
        s.display_start = s.start;
        s.display_end = s.end;
      }
      byStage[key].push(s);
    });
    var stages = STAGES.map(function (def) {
      var segs = byStage[def.id] || [];
      if (def.id === 'hook') segs = segs.filter(function (s) { return num(s.start) < 5; });
      segs.sort(function (a, b) { return a.start - b.start; });
      var start = segs.length ? Math.min.apply(null, segs.map(function (s) { return s.start; })) : 0;
      var end = segs.length ? Math.max.apply(null, segs.map(function (s) { return s.end; })) : 0;
      if (def.id === 'hook') {
        // 钩子窗：0 到 min(5, duration)；第一句跨过 5s 时文字保留完整句，时间显示到 5s
        start = 0;
        end = Math.min(5, dur || 5);
      }
      var transcript = segs.map(function (s) { return textOf(s); }).filter(Boolean).join('');
      var visual = segs.map(function (s) { return visualOf(s); }).filter(Boolean).join('；');
      var summary = '';
      if (segs.length) {
        if (def.id === 'hook') summary = '开头 ' + Math.round((end - start) * 10) / 10 + ' 秒：先说了「' + (transcript.slice(0, 30) || '（无口播）') + '」，画面是' + (visual.slice(0, 28) || '（未识别画面）') + '。' + (segs.some(function (x) { return x.crossed5; }) ? '（第一句跨过 5 秒：文字保留完整第一句，评分只读开头 5 秒。）' : '');
        else if (def.id === 'product') summary = '这一段介绍产品：口播主要讲「' + (transcript.slice(0, 34) || '（无口播）') + '」；画面为' + (visual.slice(0, 26) || '（未识别画面）') + '。';
        else if (def.id === 'mechanism') summary = '这一段讲福利/机制：提到「' + (transcript.slice(0, 34) || '（无口播）') + '」；画面为' + (visual.slice(0, 26) || '（未识别画面）') + '。';
        else summary = '结尾做进房引导：口播「' + (transcript.slice(0, 34) || '（无口播）') + '」；画面为' + (visual.slice(0, 26) || '（未识别画面）') + '。';
      }
      var present = segs.length > 0 && !!(transcript || visual);
      return {
        id: def.id, order: def.order, label: def.label, hint: def.hint, color: def.color,
        present: present, missing: !present, start: start, end: end,
        segment_ids: segs.map(function (s) { return s.id; }), segments: segs,
        transcript: transcript, visual: visual, summary: summary,
        estimated: segs.some(function (s) { return s.estimated; })
      };
    });
    if (rawStages && rawStages.length) {
      var byId = {};
      tl.forEach(function (s) { byId[s.id] = s; });
      rawStages.forEach(function (rs) {
        var sid = String(rs.id || rs.stage || '').toLowerCase();
        var st = stages.filter(function (x) { return x.id === sid; })[0];
        if (!st) return;
        st.present = !(rs.present === false || rs.missing === true);
        if (rs.present === true) st.present = true;
        st.missing = !st.present;
        if (rs.label) st.label = rs.label;
        var ids = rs.segment_ids || [];
        var mapped = ids.map(function (id) { return byId[id]; }).filter(Boolean);
        if (mapped.length) {
          st.segments = mapped.map(function (s) { return Object.assign({}, s, { stage: sid }); });
          st.segment_ids = mapped.map(function (s) { return s.id; });
          st.start = mapped[0].start;
          st.end = mapped[mapped.length - 1].end;
          st.transcript = mapped.map(function (s) { return textOf(s); }).filter(Boolean).join('');
          st.visual = mapped.map(function (s) { return visualOf(s); }).filter(Boolean).join('；');
        } else if (!st.present) {
          st.segments = []; st.segment_ids = [];
          st.start = Number(rs.start || 0); st.end = Number(rs.end || 0);
        }
        if (rs.transcript) st.transcript = rs.transcript;
        if (rs.visual) st.visual = rs.visual;
        if (rs.summary) st.summary = rs.summary;
        else if (!st.summary && st.segments.length) st.summary = '共 ' + st.segments.length + ' 段，口播从「' + st.transcript.slice(0, 26) + '」开始；画面：' + st.visual.slice(0, 24) + '。';
      });
    }
    // canonical stages 优先：按 segment_ids 回填 timeline 段 stage，保证热力/建议/阶段一致
    if (rawStages && rawStages.length) {
      var idToStage = {};
      stages.forEach(function (st) {
        (st.segment_ids || []).forEach(function (id) { idToStage[id] = st.id; });
      });
      tl.forEach(function (sg) { if (idToStage[sg.id]) sg.stage = idToStage[sg.id]; });
    }
    var present = stages.filter(function (s) { return s.present; });
    var missing = stages.filter(function (s) { return s.missing; }).map(function (s) { return s.id; });
    return { timeline: tl, stages: stages, duration: dur, coverage: coverageOf(tl, dur), missing_stages: missing, estimated: norm.estimated, present_count: present.length };
  }
  function applySeek(videoEl, t, duration) {
    if (!videoEl) return 0;
    var tt = clamp(t, duration || videoEl.duration || 0);
    try { videoEl.currentTime = tt; try { videoEl.play && videoEl.play().catch(function () {}); } catch (e) { /* noop */ } } catch (e) { /* noop */ }
    return tt;
  }
  function bindSeek(root, videoEl, duration, onSeek) {
    if (!root) return;
    root.querySelectorAll('[data-seek]').forEach(function (btn) {
      if (btn.__v33SeekBound) return;
      btn.__v33SeekBound = true;
      var raw = btn.getAttribute('data-seek');
      var t = clamp(raw, duration);
      btn.setAttribute('data-seek', String(t));
      btn.setAttribute('data-seek-target', String(t));
      if (btn.getAttribute('title') === null) btn.setAttribute('title', '跳到 ' + t + ' 秒');
      btn.addEventListener('click', function (ev) {
        if (ev && ev.preventDefault) ev.preventDefault();
        var target = clamp(btn.getAttribute('data-seek'), duration);
        var actual = applySeek(videoEl, target, duration);
        root.querySelectorAll('[data-seek]').forEach(function (x) { x.classList.remove('is-on'); });
        btn.classList.add('is-on');
        var diff = Math.abs((videoEl && videoEl.currentTime || 0) - target);
        if (videoEl) videoEl.setAttribute('data-seek-last', String(target));
        if (typeof onSeek === 'function') onSeek(target, btn, { actual: actual, diff: diff, clamped: String(raw) !== String(target) });
        if (diff > 0.5 && LF.toast) LF.toast({ type: 'info', msg: '视频跳转到 ' + Math.round(actual * 10) / 10 + ' 秒（与标注差 ' + Math.round(diff * 10) / 10 + 's，受播放器加载影响）' });
        return false;
      });
    });
  }
  LF.timeline = {
    STAGES: STAGES,
    clamp: clamp,
    buildStages: buildStages,
    coverage: coverageOf,
    normalizeTimeline: normalizeTimeline,
    applySeek: applySeek,
    bindSeek: bindSeek,
    textOf: textOf,
    visualOf: visualOf
  };
})();
