/* =============================================================================
   LIVEFLOW Quant Studio · charts.js
   Hand-drawn SVG / Canvas charts — NO chart library, NO CDN.
   All charts are responsive (DPR aware) and redraw on resize.
   ========================================================================== */
(function () {
  'use strict';
  var LF = (window.LF = window.LF || {});
  var charts = (LF.charts = LF.charts || {});

  var PAL = {
    cyan: '#35E0D0', orange: '#FF7A45', blue: '#5B8CFF', purple: '#B388FF',
    yellow: '#FFC94D', green: '#3DDC97', pink: '#FF6FA5', red: '#FF5C6C',
    muted: '#8CA0C0', faint: '#5E7194', line: '#22314F', grid: '#1A2946',
    surface: '#111B2E', bg: '#0B1220', txt: '#EAF1FB'
  };
  var TIER = { S: '#FF7A45', A: '#35E0D0', B: '#5B8CFF', C: '#8CA0C0', D: '#B388FF' };
  var DIMC = { 'D-A': PAL.cyan, 'D-B': PAL.blue, 'D-C': PAL.purple, 'D-D': PAL.yellow, share: PAL.cyan, efficiency: PAL.blue, scale_capacity: PAL.purple, traffic_ability: PAL.yellow };
  var FONT = '"Microsoft YaHei","PingFang SC",system-ui,sans-serif';

  charts.PAL = PAL;
  charts.DIMC = DIMC;
  charts.tierColor = function (t) { return TIER[t] || PAL.muted; };
  charts.dimColor = function (d) { return DIMC[d] || PAL.cyan; };
  charts.theme = 'dark';

  /* ---------- light/dark palette (Round4 beauty light) ---------- */
  function cssVar(name, fb) {
    try {
      var v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
      return v || fb;
    } catch (e) { return fb; }
  }
  charts.setTheme = function (theme) {
    theme = theme === 'light' ? 'light' : 'dark';
    charts.theme = theme;
    if (theme === 'light') {
      var c1 = cssVar('--lf-chart-1', '#D9828F'), c2 = cssVar('--lf-chart-2', '#C8A24A'), c3 = cssVar('--lf-chart-3', '#E9B29C'), c4 = cssVar('--lf-chart-4', '#A497C6'), c5 = cssVar('--lf-chart-5', '#7FA08C'), c6 = cssVar('--lf-chart-6', '#6B4A57');
      PAL.cyan = c1; PAL.orange = c2; PAL.blue = c4; PAL.purple = c4; PAL.yellow = c2; PAL.green = c5; PAL.pink = c1; PAL.red = '#D96A6A';
      PAL.muted = cssVar('--lf-text-2', '#6C525D'); PAL.faint = cssVar('--lf-text-3', '#7C6470');
      PAL.line = cssVar('--lf-border-1', '#EFE0D8'); PAL.grid = cssVar('--lf-chart-grid', '#E9DED8');
      PAL.surface = cssVar('--lf-bg-card', '#FFFFFF'); PAL.bg = cssVar('--lf-bg-1', '#FDF8F4'); PAL.txt = cssVar('--lf-text-1', '#3E2B33');
      TIER.S = cssVar('--lf-tier-s', '#C8A24A'); TIER.A = cssVar('--lf-tier-a', '#D9828F'); TIER.B = cssVar('--lf-tier-b', '#A497C6'); TIER.C = cssVar('--lf-tier-c', '#E9B29C'); TIER.D = cssVar('--lf-tier-d', '#C9B7AC');
      DIMC['D-A'] = c1; DIMC['D-B'] = c4; DIMC['D-C'] = c3; DIMC['D-D'] = c2;
      DIMC.share = c1; DIMC.efficiency = c4; DIMC.scale_capacity = c3; DIMC.traffic_ability = c2;
    } else {
      PAL.cyan = '#35E0D0'; PAL.orange = '#FF7A45'; PAL.blue = '#5B8CFF'; PAL.purple = '#B388FF'; PAL.yellow = '#FFC94D'; PAL.green = '#3DDC97'; PAL.pink = '#FF6FA5'; PAL.red = '#FF5C6C';
      PAL.muted = '#8CA0C0'; PAL.faint = '#5E7194'; PAL.line = '#22314F'; PAL.grid = '#1A2946';
      PAL.surface = '#111B2E'; PAL.bg = '#0B1220'; PAL.txt = '#EAF1FB';
      TIER.S = '#FF7A45'; TIER.A = '#35E0D0'; TIER.B = '#5B8CFF'; TIER.C = '#8CA0C0'; TIER.D = '#B388FF';
      DIMC['D-A'] = '#35E0D0'; DIMC['D-B'] = '#5B8CFF'; DIMC['D-C'] = '#B388FF'; DIMC['D-D'] = '#FFC94D';
      DIMC.share = '#35E0D0'; DIMC.efficiency = '#5B8CFF'; DIMC.scale_capacity = '#B388FF'; DIMC.traffic_ability = '#FFC94D';
    }
    try { redrawAll(); } catch (e) { /* noop */ }
  };

  var registry = [];
  function mount(canvas, draw) {
    canvas.__lfDraw = draw;
    if (registry.indexOf(canvas) < 0) registry.push(canvas);
    draw();
  }
  charts.mount = mount;
  function redrawAll() {
    for (var i = 0; i < registry.length; i++) {
      var c = registry[i];
      if (!c || !c.isConnected) continue;
      try { if (c.offsetParent !== null || c.getBoundingClientRect().width > 0) c.__lfDraw(); } catch (e) {/* noop */}
    }
  }
  charts.redrawAll = redrawAll;
  var rt = null;
  window.addEventListener('resize', function () {
    if (rt) clearTimeout(rt);
    rt = setTimeout(redrawAll, 140);
  });

  function setup(canvas, height) {
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var w = canvas.clientWidth || (canvas.parentElement ? canvas.parentElement.clientWidth : 0) || 600;
    canvas.width = Math.max(1, Math.round(w * dpr));
    canvas.height = Math.max(1, Math.round(height * dpr));
    canvas.style.height = height + 'px';
    var ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, height);
    return { ctx: ctx, w: w, h: height };
  }

  function rr(ctx, x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }
  charts.roundRect = rr;

  function font(size, weight) {
    return (weight || 400) + ' ' + size + 'px ' + FONT;
  }

  /* ------------------------------------------------------------------ histogram */
  /* opts: {bins:[{lo,hi,count,tier}], thresholds:[{value,tier,label}], height, mean, median} */
  charts.histogram = function (canvas, opts) {
    var draw = function () {
      var h = opts.height || 300;
      var s = setup(canvas, h), ctx = s.ctx, w = s.w;
      var padL = 34, padR = 14, padT = 16, padB = 34;
      var iw = w - padL - padR, ih = h - padT - padB;
      var bins = opts.bins || [];
      if (!bins.length) { ctx.fillStyle = PAL.faint; ctx.font = font(11); ctx.textAlign = 'center'; ctx.fillText('暂无数据', w / 2, h / 2); return; }
      var maxC = 0;
      bins.forEach(function (b) { maxC = Math.max(maxC, b.count || 0); });
      maxC = Math.max(2, Math.ceil(maxC * 1.25));
      // grid
      ctx.strokeStyle = PAL.grid; ctx.lineWidth = 1;
      ctx.font = font(9); ctx.fillStyle = PAL.faint; ctx.textAlign = 'right';
      for (var g = 0; g <= 4; g++) {
        var y = padT + ih - (ih * g / 4);
        ctx.beginPath(); ctx.moveTo(padL, y + 0.5); ctx.lineTo(w - padR, y + 0.5); ctx.stroke();
        ctx.fillText(String(Math.round(maxC * g / 4)), padL - 7, y + 3);
      }
      // bars
      var n = bins.length, gap = 4;
      var bw = Math.max(6, (iw - gap * (n - 1)) / n);
      bins.forEach(function (b, i) {
        var x = padL + i * (bw + gap);
        var bh = ih * (b.count || 0) / maxC;
        var y = padT + ih - bh;
        var col = TIER[b.tier] || PAL.cyan;
        var grad = ctx.createLinearGradient(0, y, 0, padT + ih);
        grad.addColorStop(0, col);
        grad.addColorStop(1, col + '22');
        ctx.fillStyle = grad;
        rr(ctx, x, y, bw, Math.max(bh, b.count ? 3 : 1), 4); ctx.fill();
        ctx.strokeStyle = col + '55'; ctx.lineWidth = 1; ctx.stroke();
        if (b.count) {
          ctx.fillStyle = PAL.txt; ctx.font = font(9, 600); ctx.textAlign = 'center';
          ctx.fillText(String(b.count), x + bw / 2, y - 5);
        }
        ctx.fillStyle = PAL.faint; ctx.font = font(8.5); ctx.textAlign = 'center';
        ctx.fillText(String(b.lo), x + bw / 2, padT + ih + 13);
      });
      // x-axis label
      ctx.fillStyle = PAL.faint; ctx.font = font(9); ctx.textAlign = 'right';
      ctx.fillText('DEI 分档区间', w - padR, h - 4);
      // threshold guide lines
      (opts.thresholds || []).forEach(function (t) {
        var total = bins[bins.length - 1].hi - bins[0].lo;
        var rel = (t.value - bins[0].lo) / total;
        if (rel < 0 || rel > 1) return;
        var x = padL + iw * rel;
        ctx.save();
        ctx.setLineDash([4, 4]); ctx.strokeStyle = TIER[t.tier] || PAL.muted; ctx.globalAlpha = 0.75; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(x, padT - 4); ctx.lineTo(x, padT + ih + 2); ctx.stroke();
        ctx.restore();
      });
      // mean line
      if (opts.mean != null) {
        var total2 = bins[bins.length - 1].hi - bins[0].lo;
        var rel2 = (opts.mean - bins[0].lo) / total2;
        if (rel2 >= 0 && rel2 <= 1) {
          var mx = padL + iw * rel2;
          ctx.save(); ctx.setLineDash([2, 3]); ctx.strokeStyle = '#EAF1FB'; ctx.globalAlpha = 0.6; ctx.lineWidth = 1.2;
          ctx.beginPath(); ctx.moveTo(mx, padT - 6); ctx.lineTo(mx, padT + ih + 2); ctx.stroke();
          ctx.restore();
          ctx.fillStyle = '#EAF1FB'; ctx.font = font(8.5, 600); ctx.textAlign = 'center';
          ctx.fillText('均值 ' + opts.mean.toFixed(1), mx, padT - 8);
        }
      }
    };
    mount(canvas, draw);
  };

  /* ------------------------------------------------------------------ radar */
  /* opts: {labels:[], values:[], height, color?, max?, compare?, compareLabel?} */
  charts.radar = function (canvas, opts) {
    var draw = function () {
      var h = opts.height || 300;
      var s = setup(canvas, h), ctx = s.ctx, w = s.w;
      var cx = w / 2, cy = h / 2 + 4, R = Math.min(w, h) / 2 - 42;
      var labels = opts.labels || [], vals = opts.values || [];
      var n = labels.length;
      if (!n) return;
      var max = opts.max || 100;
      var rings = 4;
      var start = -Math.PI / 2;
      // rings
      for (var r = 1; r <= rings; r++) {
        var rad = R * r / rings;
        ctx.beginPath();
        for (var i = 0; i < n; i++) {
          var a = start + i * 2 * Math.PI / n;
          var x = cx + Math.cos(a) * rad, y = cy + Math.sin(a) * rad;
          if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.strokeStyle = r === rings ? '#2C3F63' : PAL.grid;
        ctx.lineWidth = 1;
        ctx.stroke();
        if (r % 2 === 0) {
          ctx.fillStyle = PAL.faint; ctx.font = font(8); ctx.textAlign = 'center';
          ctx.fillText(String(Math.round(max * r / rings)), cx, cy - rad + 9);
        }
      }
      // spokes + labels
      for (var j = 0; j < n; j++) {
        var ang = start + j * 2 * Math.PI / n;
        var ex = cx + Math.cos(ang) * R, ey = cy + Math.sin(ang) * R;
        ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(ex, ey);
        ctx.strokeStyle = PAL.grid; ctx.lineWidth = 1; ctx.stroke();
        var lx = cx + Math.cos(ang) * (R + 20), ly = cy + Math.sin(ang) * (R + 20);
        ctx.fillStyle = PAL.muted; ctx.font = font(9.5);
        var align = Math.abs(Math.cos(ang)) < 0.25 ? 'center' : (Math.cos(ang) > 0 ? 'left' : 'right');
        ctx.textAlign = align;
        ctx.fillText(labels[j], lx, ly + 3);
      }
      // compare polygon (global prior baseline)
      if (opts.compare && opts.compare.length) {
        ctx.beginPath();
        for (var c = 0; c < n; c++) {
          var ca = start + c * 2 * Math.PI / n;
          var cr = R * Math.max(0, Math.min(1, (opts.compare[c] || 0) / max));
          var cxp = cx + Math.cos(ca) * cr, cyp = cy + Math.sin(ca) * cr;
          if (c === 0) ctx.moveTo(cxp, cyp); else ctx.lineTo(cxp, cyp);
        }
        ctx.closePath();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = '#8CA0C088'; ctx.lineWidth = 1.2; ctx.stroke();
        ctx.setLineDash([]);
      }
      // value polygon
      var col = opts.color || PAL.cyan;
      ctx.beginPath();
      for (var k = 0; k < n; k++) {
        var va = start + k * 2 * Math.PI / n;
        var vr = R * Math.max(0, Math.min(1, (vals[k] || 0) / max));
        var vx = cx + Math.cos(va) * vr, vy = cy + Math.sin(va) * vr;
        if (k === 0) ctx.moveTo(vx, vy); else ctx.lineTo(vx, vy);
      }
      ctx.closePath();
      var grad = ctx.createRadialGradient(cx, cy, 4, cx, cy, R);
      grad.addColorStop(0, col + '66');
      grad.addColorStop(1, col + '14');
      ctx.fillStyle = grad; ctx.fill();
      ctx.strokeStyle = col; ctx.lineWidth = 1.8; ctx.stroke();
      // dots + values
      for (var m = 0; m < n; m++) {
        var ma = start + m * 2 * Math.PI / n;
        var mr = R * Math.max(0, Math.min(1, (vals[m] || 0) / max));
        var mx2 = cx + Math.cos(ma) * mr, my2 = cy + Math.sin(ma) * mr;
        ctx.beginPath(); ctx.arc(mx2, my2, 3.4, 0, Math.PI * 2);
        ctx.fillStyle = '#0B1220'; ctx.fill();
        ctx.strokeStyle = col; ctx.lineWidth = 1.6; ctx.stroke();
      }
    };
    mount(canvas, draw);
  };

  /* ------------------------------------------------------------------ gauge */
  /* opts: {value, thresholds:{S,A,B,C}, height, label} */
  charts.gauge = function (canvas, opts) {
    var draw = function () {
      var h = opts.height || 260;
      var s = setup(canvas, h), ctx = s.ctx, w = s.w;
      var cx = w / 2, cy = h / 2 + 22, R = Math.min(w / 2, h) - 40;
      var start = Math.PI * 0.75, end = Math.PI * 2.25;
      var min = 0, max = 100;
      var th = opts.thresholds || { S: 67.04, A: 54.9, B: 46.02, C: 38.52 };
      var segs = [
        { from: min, to: th.C, color: TIER.D, tier: 'D' },
        { from: th.C, to: th.B, color: TIER.C, tier: 'C' },
        { from: th.B, to: th.A, color: TIER.B, tier: 'B' },
        { from: th.A, to: th.S, color: TIER.A, tier: 'A' },
        { from: th.S, to: max, color: TIER.S, tier: 'S' }
      ];
      var lw = 16;
      var light = charts.theme === 'light';
      var trackColor = light ? cssVar('--lf-chart-bar-track', '#F2E7DF') : '#18263F';
      var innerColor = light ? cssVar('--lf-bg-card', '#FFFFFF') : 'rgba(9,16,32,.9)';
      var tickColor = light ? cssVar('--lf-bg-card', '#FFFFFF') : '#0B1220';
      var segBorder = light ? cssVar('--lf-border-1', '#EFE0D8') : 'rgba(0,0,0,0)';
      // track
      ctx.beginPath(); ctx.arc(cx, cy, R, start, end); ctx.strokeStyle = trackColor; ctx.lineWidth = lw + 6; ctx.lineCap = 'butt'; ctx.stroke();
      // segments
      segs.forEach(function (sg) {
        var a1 = start + (end - start) * (sg.from - min) / (max - min);
        var a2 = start + (end - start) * (sg.to - min) / (max - min);
        ctx.beginPath(); ctx.arc(cx, cy, R, a1, a2);
        ctx.strokeStyle = sg.color; ctx.lineWidth = lw; ctx.lineCap = 'butt'; ctx.globalAlpha = light ? 0.95 : 0.92; ctx.stroke(); ctx.globalAlpha = 1;
      });
      // inner arc
      ctx.beginPath(); ctx.arc(cx, cy, R - lw / 2 - 3, start, end); ctx.strokeStyle = innerColor; ctx.lineWidth = 1; ctx.stroke();
      // threshold tick labels
      segs.forEach(function (sg, i) {
        if (i === 0) return;
        var a = start + (end - start) * (sg.from - min) / (max - min);
        var x1 = cx + Math.cos(a) * (R - lw / 2 - 2), y1 = cy + Math.sin(a) * (R - lw / 2 - 2);
        var x2 = cx + Math.cos(a) * (R + lw / 2 + 3), y2 = cy + Math.sin(a) * (R + lw / 2 + 3);
        ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.strokeStyle = tickColor; ctx.lineWidth = 2; ctx.stroke();
        var lx = cx + Math.cos(a) * (R + lw / 2 + 13), ly = cy + Math.sin(a) * (R + lw / 2 + 13);
        ctx.fillStyle = PAL.faint; ctx.font = font(8.5); ctx.textAlign = 'center';
        ctx.fillText(sg.from.toFixed(0), lx, ly + 3);
      });
      // value
      var val = Math.max(min, Math.min(max, opts.value == null ? 0 : opts.value));
      var va = start + (end - start) * (val - min) / (max - min);
      if (!opts.minimal) {
        var vx = cx + Math.cos(va) * (R - lw / 2 - 14), vy = cy + Math.sin(va) * (R - lw / 2 - 14);
        ctx.beginPath(); ctx.moveTo(cx + Math.cos(va) * 8, cy + Math.sin(va) * 8); ctx.lineTo(vx, vy);
        ctx.strokeStyle = '#EAF1FB'; ctx.lineWidth = 2.2; ctx.lineCap = 'round'; ctx.stroke();
        ctx.beginPath(); ctx.arc(cx, cy, 5, 0, Math.PI * 2); ctx.fillStyle = '#EAF1FB'; ctx.fill();
        ctx.beginPath(); ctx.arc(cx, cy, 2.2, 0, Math.PI * 2); ctx.fillStyle = PAL.bg; ctx.fill();
      }
      // center score
      ctx.textAlign = 'center';
      ctx.fillStyle = PAL.txt; ctx.font = font(opts.minimal ? 32 : 30, 800);
      ctx.fillText(val.toFixed(opts.minimal ? 2 : 1), cx, opts.minimal ? cy + 4 : cy - 30);
      ctx.fillStyle = opts.color || PAL.faint; ctx.font = font(10, 700);
      ctx.fillText(opts.label || 'DEI', cx, opts.minimal ? cy + 22 : cy - 13);
      if (!opts.minimal) {
        var tier = opts.tier || '—';
        ctx.font = font(10.5, 800);
        ctx.fillStyle = charts.tierColor(tier);
        ctx.fillText('分档 ' + tier, cx, cy + 20);
      }
    };
    mount(canvas, draw);
  };

  /* ------------------------------------------------------------------ donut */
  /* opts: {data:[{label,value,color}], height, centerLabel, centerValue} */
  charts.donut = function (canvas, opts) {
    var draw = function () {
      var h = opts.height || 220;
      var s = setup(canvas, h), ctx = s.ctx, w = s.w;
      var cx = w / 2, cy = h / 2, R = Math.min(w, h) / 2 - 14, inner = R * 0.62;
      var data = opts.data || [];
      var total = data.reduce(function (a, b) { return a + (b.value || 0); }, 0) || 1;
      var a0 = -Math.PI / 2;
      data.forEach(function (d) {
        var a1 = a0 + (d.value / total) * Math.PI * 2;
        ctx.beginPath();
        ctx.arc(cx, cy, R, a0 + 0.012, a1 - 0.012);
        ctx.arc(cx, cy, inner, a1 - 0.012, a0 + 0.012, true);
        ctx.closePath();
        ctx.fillStyle = d.color || PAL.cyan;
        ctx.globalAlpha = 0.9;
        ctx.fill();
        ctx.globalAlpha = 1;
        a0 = a1;
      });
      // center
      ctx.textAlign = 'center';
      ctx.fillStyle = PAL.txt; ctx.font = font(22, 800);
      ctx.fillText(opts.centerValue != null ? String(opts.centerValue) : String(total), cx, cy + 2);
      ctx.fillStyle = PAL.faint; ctx.font = font(9);
      ctx.fillText(opts.centerLabel || '样本', cx, cy + 17);
    };
    mount(canvas, draw);
  };

  /* ------------------------------------------------------------------ vertical bars */
  /* opts: {labels:[], values:[], colors:[], height, yMax, unit, label} */
  charts.bars = function (canvas, opts) {
    var draw = function () {
      var h = opts.height || 200;
      var s = setup(canvas, h), ctx = s.ctx, w = s.w;
      var padL = 28, padR = 10, padT = 14, padB = 26;
      var iw = w - padL - padR, ih = h - padT - padB;
      var vals = opts.values || [], labels = opts.labels || [];
      var max = opts.yMax || Math.max.apply(null, vals.concat([1]));
      max = max * 1.2;
      ctx.strokeStyle = PAL.grid; ctx.lineWidth = 1;
      for (var g = 0; g <= 3; g++) {
        var y = padT + ih - ih * g / 3;
        ctx.beginPath(); ctx.moveTo(padL, y + .5); ctx.lineTo(w - padR, y + .5); ctx.stroke();
      }
      var n = vals.length, gap = 8;
      var bw = Math.max(8, (iw - gap * (n - 1)) / n);
      vals.forEach(function (v, i) {
        var x = padL + i * (bw + gap);
        var bh = ih * (v || 0) / max;
        var y = padT + ih - bh;
        var col = (opts.colors && opts.colors[i]) || PAL.cyan;
        var grad = ctx.createLinearGradient(0, y, 0, padT + ih);
        grad.addColorStop(0, col); grad.addColorStop(1, col + '1A');
        ctx.fillStyle = grad; rr(ctx, x, y, bw, Math.max(bh, 2), 3); ctx.fill();
        ctx.fillStyle = PAL.txt; ctx.font = font(8.5, 600); ctx.textAlign = 'center';
        if (v) ctx.fillText(String(v), x + bw / 2, y - 4);
        ctx.fillStyle = PAL.faint; ctx.font = font(8.5); ctx.textAlign = 'center';
        ctx.fillText(labels[i] || '', x + bw / 2, padT + ih + 13);
      });
    };
    mount(canvas, draw);
  };

  /* ------------------------------------------------------------------ horizontal bar chart */
  /* opts: {rows:[{label,value,color,note}], height?, max?} — canvas version (compact) */
  charts.hbars = function (canvas, opts) {
    var draw = function () {
      var rows = opts.rows || [];
      var h = opts.height || Math.max(80, rows.length * 26 + 10);
      var s = setup(canvas, h), ctx = s.ctx, w = s.w;
      var labW = opts.labelWidth || 74, padR = 44;
      var bw = w - labW - padR;
      var max = opts.max || 100;
      rows.forEach(function (r, i) {
        var y = 6 + i * 26;
        ctx.fillStyle = PAL.muted; ctx.font = font(9.5); ctx.textAlign = 'left';
        ctx.fillText(r.label, 0, y + 12);
        ctx.fillStyle = 'rgba(255,255,255,.055)';
        rr(ctx, labW, y + 3, bw, 8, 4); ctx.fill();
        var vw = bw * Math.max(0, Math.min(1, (r.value || 0) / max));
        var col = r.color || PAL.cyan;
        var grad = ctx.createLinearGradient(labW, 0, labW + bw, 0);
        grad.addColorStop(0, col); grad.addColorStop(1, col + '88');
        ctx.fillStyle = grad; rr(ctx, labW, y + 3, Math.max(vw, 2), 8, 4); ctx.fill();
        ctx.fillStyle = PAL.txt; ctx.font = font(9.5, 600); ctx.textAlign = 'right';
        ctx.fillText(r.value == null ? '—' : (Math.round(r.value * 10) / 10) + (opts.unit || ''), w, y + 12);
      });
    };
    mount(canvas, draw);
  };

  /* ------------------------------------------------------------------ helpers */
  charts.sparkline = function (values, color, w, h) {
    w = w || 64; h = h || 20;
    if (!values || !values.length) return '';
    var min = Math.min.apply(null, values), max = Math.max.apply(null, values);
    var span = max - min || 1;
    var pts = values.map(function (v, i) {
      return (i / (values.length - 1) * w).toFixed(1) + ',' + (h - 2 - (v - min) / span * (h - 4)).toFixed(1);
    }).join(' ');
    return '<svg width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + ' ' + h + '" aria-hidden="true"><polyline points="' + pts + '" fill="none" stroke="' + color + '" stroke-width="1.4" stroke-linejoin="round" stroke-linecap="round" opacity=".85"/></svg>';
  };

  /* heat color: mix from base dark to dimension color based on ratio 0..1 */
  function hexToRgb(hex) {
    hex = hex.replace('#', '');
    if (hex.length === 3) hex = hex.split('').map(function (c) { return c + c; }).join('');
    return [parseInt(hex.substr(0, 2), 16), parseInt(hex.substr(2, 2), 16), parseInt(hex.substr(4, 2), 16)];
  }
  charts.heatColor = function (ratio, baseHex) {
    var base = hexToRgb(baseHex || PAL.cyan);
    var dark, light;
    var t = Math.max(0, Math.min(1, ratio));
    if (charts.theme === 'light') {
      dark = [255, 249, 245];
      var r = Math.round(dark[0] + (base[0] - dark[0]) * (0.18 + t * 0.82) * 0.9);
      var g = Math.round(dark[1] + (base[1] - dark[1]) * (0.18 + t * 0.82) * 0.9);
      var b = Math.round(dark[2] + (base[2] - dark[2]) * (0.18 + t * 0.82) * 0.9);
      return { bg: 'rgb(' + r + ',' + g + ',' + b + ')', dark: true };
    }
    dark = [17, 27, 46];
    var r2 = Math.round(dark[0] + (base[0] - dark[0]) * t);
    var g2 = Math.round(dark[1] + (base[1] - dark[1]) * t);
    var b2 = Math.round(dark[2] + (base[2] - dark[2]) * t);
    var lum = (0.299 * r2 + 0.587 * g2 + 0.114 * b2) / 255;
    return { bg: 'rgb(' + r2 + ',' + g2 + ',' + b2 + ')', dark: lum < 0.55 };
  };

  /* tier color scale bar as HTML */
  charts.scaleBar = function (thresholds, opts) {
    opts = opts || {};
    var th = thresholds || { S: 67.04, A: 54.9, B: 46.02, C: 38.52 };
    var segs = [
      { tier: 'D', from: 0, to: th.C, color: TIER.D },
      { tier: 'C', from: th.C, to: th.B, color: TIER.C },
      { tier: 'B', from: th.B, to: th.A, color: TIER.B },
      { tier: 'A', from: th.A, to: th.S, color: TIER.A },
      { tier: 'S', from: th.S, to: 100, color: TIER.S }
    ];
    var bars = segs.map(function (s) {
      return '<span style="width:' + (s.to - s.from) + '%;background:' + s.color + '" title="' + s.tier + ' ' + s.from + '–' + s.to + '"></span>';
    }).join('');
    var marks = [
      { v: th.C, t: 'C ' + th.C.toFixed(1), align: 'left' },
      { v: th.B, t: 'B ' + th.B.toFixed(1) },
      { v: th.A, t: 'A ' + th.A.toFixed(1) },
      { v: th.S, t: 'S ' + th.S.toFixed(1) }
    ];
    var mh = marks.map(function (m) {
      return '<span class="scale-mark" style="left:' + m.v + '%">' + m.t + '</span>';
    }).join('');
    return '<div class="scale-line"><div class="scale-bar">' + bars + '</div><div class="scale-marks">' + mh + '</div></div>';
  };

  /* ------------------------------------------------------------------ model structure SVG */
  /* model: {dimensions, indicators, thresholds} */
  charts.structureSVG = function (model) {
    var dims = model.dimensions || [];
    var inds = model.indicators || [];
    var W = 980, H = 500;
    var dimOrder = ['share', 'efficiency', 'scale_capacity', 'traffic_ability'];
    var dimNames = { share: 'D-A 导流份额', efficiency: 'D-B 引流效率', scale_capacity: 'D-C 规模与承接', traffic_ability: 'D-D 流量能力' };
    var dimColors = { share: PAL.cyan, efficiency: PAL.blue, scale_capacity: PAL.purple, traffic_ability: PAL.yellow };
    var byDim = {};
    inds.forEach(function (i) { (byDim[i.dim] = byDim[i.dim] || []).push(i); });
    var parts = [];
    parts.push('<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="I1-I9 指标到 4 维度到 DEI 的结构图" xmlns="http://www.w3.org/2000/svg">');
    parts.push('<defs>');
    parts.push('<linearGradient id="deiGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1E3A5F"/><stop offset="1" stop-color="#12233C"/></linearGradient>');
    parts.push('<filter id="glow" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>');
    parts.push('</defs>');
    // column headers
    parts.push('<text x="30" y="26" fill="#5E7194" font-size="10" font-family="Microsoft YaHei">指标池 I1–I9（9 指标）</text>');
    parts.push('<text x="470" y="26" fill="#5E7194" font-size="10" font-family="Microsoft YaHei">效果维度（4 维 · 权重）</text>');
    parts.push('<text x="756" y="26" fill="#5E7194" font-size="10" font-family="Microsoft YaHei">综合指数</text>');
    // dim cards geometry
    var dimH = 92, dimGap = 16, dimY0 = 52;
    var dimX = 452, dimW = 208;
    var dimPos = {};
    dimOrder.forEach(function (d, idx) {
      dimPos[d] = { x: dimX, y: dimY0 + idx * (dimH + dimGap), w: dimW, h: dimH };
    });
    // indicator pills
    var pillW = 116, pillH = 30, colGap = 12, rowGap = 12;
    var groupX = 24;
    dimOrder.forEach(function (d, di) {
      var list = byDim[d] || [];
      var col = dimColors[d];
      var gy = dimY0 + di * (dimH + dimGap);
      // group label plate
      parts.push('<rect x="' + (groupX - 10) + '" y="' + (gy + 2) + '" width="' + (pillW * 2 + colGap + 26) + '" height="' + (dimH + 6) + '" rx="12" fill="' + col + '0A" stroke="' + col + '22"/>');
      list.forEach(function (ind, k) {
        var px = groupX + (k % 2) * (pillW + colGap);
        var py = gy + 12 + Math.floor(k / 2) * (pillH + rowGap) * 1.02;
        // keep within dim card height
        if (py + pillH > gy + dimH + 4) py = gy + dimH - pillH - 2;
        var cx = px + pillW, cy = py + pillH / 2;
        // connector to dim card
        var tx = dimPos[d].x, ty = dimPos[d].y + dimH / 2;
        var mx = (cx + tx) / 2;
        parts.push('<path d="M' + cx + ' ' + cy + ' C ' + mx + ' ' + cy + ', ' + mx + ' ' + ty + ', ' + tx + ' ' + ty + '" fill="none" stroke="' + col + '55" stroke-width="1.1"/>');
        parts.push('<rect x="' + px + '" y="' + py + '" width="' + pillW + '" height="' + pillH + '" rx="8" fill="#101B2E" stroke="' + col + '66"/>');
        parts.push('<text x="' + (px + 9) + '" y="' + (py + 13) + '" fill="' + col + '" font-size="10.5" font-weight="700" font-family="Consolas,Microsoft YaHei">' + ind.id + '</text>');
        parts.push('<text x="' + (px + 9) + '" y="' + (py + 24) + '" fill="#8CA0C0" font-size="8.5" font-family="Microsoft YaHei">' + ind.name.slice(0, 9) + '</text>');
        var wtxt = Math.round((ind.final || 0) * 100) + '%';
        parts.push('<text x="' + (px + pillW - 8) + '" y="' + (py + 18) + '" fill="#5E7194" font-size="8" text-anchor="end" font-family="Consolas">' + wtxt + '</text>');
      });
    });
    // dim cards
    dimOrder.forEach(function (d) {
      var p = dimPos[d], col = dimColors[d];
      var dm = dims.filter(function (x) { return x.id === d; })[0] || {};
      var final = dm.final != null ? dm.final : 0;
      var lo = dm.lo != null ? dm.lo : final, hi = dm.hi != null ? dm.hi : final;
      parts.push('<rect x="' + p.x + '" y="' + p.y + '" width="' + p.w + '" height="' + p.h + '" rx="12" fill="' + col + '10" stroke="' + col + '66"/>');
      parts.push('<text x="' + (p.x + 13) + '" y="' + (p.y + 20) + '" fill="' + col + '" font-size="12" font-weight="800" font-family="Microsoft YaHei">' + (dm.code || '') + ' · ' + (dm.name || dimNames[d]) + '</text>');
      parts.push('<text x="' + (p.x + 13) + '" y="' + (p.y + 37) + '" fill="#8CA0C0" font-size="9" font-family="Microsoft YaHei">维度权重（类内条件化）</text>');
      parts.push('<text x="' + (p.x + 13) + '" y="' + (p.y + 62) + '" fill="#EAF1FB" font-size="23" font-weight="800" font-family="Consolas">' + final.toFixed(4) + '</text>');
      parts.push('<text x="' + (p.x + 105) + '" y="' + (p.y + 62) + '" fill="#5E7194" font-size="8.5" font-family="Consolas">95%CI ' + lo.toFixed(3) + '–' + hi.toFixed(3) + '</text>');
      // mini bar
      var bx = p.x + 13, by = p.y + 72, bwd = p.w - 26;
      parts.push('<rect x="' + bx + '" y="' + by + '" width="' + bwd + '" height="6" rx="3" fill="#0B1220"/>');
      parts.push('<rect x="' + bx + '" y="' + by + '" width="' + (bwd * Math.min(1, final * 2.4)) + '" height="6" rx="3" fill="' + col + '"/>');
      // connector to DEI
      var deiX = 700, deiY = H / 2;
      var sx = p.x + p.w, sy = p.y + p.h / 2;
      var mxx = (sx + deiX) / 2;
      parts.push('<path d="M' + sx + ' ' + sy + ' C ' + mxx + ' ' + sy + ', ' + mxx + ' ' + deiY + ', ' + deiX + ' ' + deiY + '" fill="none" stroke="' + col + '66" stroke-width="1.4"/>');
    });
    // DEI card
    var deiX = 700, deiW = 254, deiH = 210, deiY = (H - deiH) / 2;
    parts.push('<rect x="' + deiX + '" y="' + deiY + '" width="' + deiW + '" height="' + deiH + '" rx="16" fill="url(#deiGrad)" stroke="#35E0D088" filter="url(#glow)"/>');
    parts.push('<text x="' + (deiX + 20) + '" y="' + (deiY + 30) + '" fill="#35E0D0" font-size="11" font-weight="700" letter-spacing="1" font-family="Microsoft YaHei">DEI · 导流效果指数</text>');
    parts.push('<text x="' + (deiX + 20) + '" y="' + (deiY + 62) + '" fill="#EAF1FB" font-size="30" font-weight="800" font-family="Consolas">0 – 100</text>');
    parts.push('<text x="' + (deiX + 20) + '" y="' + (deiY + 84) + '" fill="#8CA0C0" font-size="9" font-family="Microsoft YaHei">4 维加权综合 · 可用维度归一化</text>');
    var thr = model.thresholds || {};
    var tys = [['S', thr.S, '#FF7A45'], ['A', thr.A, '#35E0D0'], ['B', thr.B, '#5B8CFF'], ['C', thr.C, '#8CA0C0']];
    tys.forEach(function (t, i) {
      var y = deiY + 108 + i * 22;
      parts.push('<circle cx="' + (deiX + 27) + '" cy="' + (y - 4) + '" r="5" fill="' + t[2] + '"/>');
      parts.push('<text x="' + (deiX + 40) + '" y="' + y + '" fill="#C7D5EC" font-size="10" font-family="Microsoft YaHei">' + t[0] + ' ≥ ' + Number(t[1]).toFixed(2) + '</text>');
      parts.push('<text x="' + (deiX + deiW - 18) + '" y="' + y + '" fill="#5E7194" font-size="8.5" text-anchor="end" font-family="Consolas">' + Number(t[1]).toFixed(2) + '</text>');
    });
    // formula footer
    parts.push('<text x="24" y="' + (H - 16) + '" fill="#5E7194" font-size="9" font-family="Microsoft YaHei">DEI = 100 × Σ W_d·Z_d / Σ W_d（可用维度归一化） · Z_d 可由实测指标或内容因子代理（source=proxy/blend）</text>');
    parts.push('</svg>');
    return parts.join('');
  };

  /* ------------------------------------------------------------------ mini flow svg for skill page */
  charts.skillFlowSVG = function () {
    var W = 940, H = 190;
    var nodes = [
      { x: 18, t: '输入', s: 'mp4 / 文案 / 关键帧', c: PAL.cyan },
      { x: 198, t: '拆解', s: '抽帧·镜头·四阶段', c: PAL.blue },
      { x: 378, t: '特征', s: '文本 × 画面语义', c: PAL.cyan },
      { x: 558, t: '分类', s: 'K1-K6 × A/B/C', c: PAL.purple },
      { x: 738, t: 'DEI 评分', s: '4 维 · 9 指标', c: PAL.orange }
    ];
    var out = ['<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="skill 处理流程" xmlns="http://www.w3.org/2000/svg">'];
    nodes.forEach(function (n, i) {
      out.push('<rect x="' + n.x + '" y="58" width="164" height="72" rx="12" fill="' + n.c + '10" stroke="' + n.c + '55"/>');
      out.push('<text x="' + (n.x + 82) + '" y="86" fill="' + n.c + '" font-size="12" font-weight="700" text-anchor="middle" font-family="Microsoft YaHei">' + n.t + '</text>');
      out.push('<text x="' + (n.x + 82) + '" y="105" fill="#8CA0C0" font-size="9" text-anchor="middle" font-family="Microsoft YaHei">' + n.s + '</text>');
      if (i < nodes.length - 1) {
        var x1 = n.x + 164, x2 = nodes[i + 1].x;
        out.push('<path d="M' + (x1 + 4) + ' 94 L' + (x2 - 6) + ' 94" stroke="#2C3F63" stroke-width="1.4" marker-end="url(#arr)"/>');
      }
    });
    out.push('<defs><marker id="arr" markerWidth="7" markerHeight="7" refX="5" refY="3.5" orient="auto"><path d="M0 0 L7 3.5 L0 7z" fill="#2C3F63"/></marker></defs>');
    out.push('<rect x="18" y="146" width="884" height="30" rx="9" fill="#35E0D008" stroke="#35E0D022"/>');
    out.push('<text x="30" y="165" fill="#35E0D0" font-size="9.5" font-family="Microsoft YaHei">输出：report.md / report.html · 07_classify.json · 08_score_v2.json · 09_advice_v2.json · decomposition.json</text>');
    out.push('<text x="902" y="165" fill="#5E7194" font-size="9" text-anchor="end" font-family="Microsoft YaHei">7 步固定工作流 · 每步有校验门</text>');
    out.push('</svg>');
    return out.join('');
  };

  /* ------------------------------------------------------------------ radar axis labels in Chinese with values */
  charts.radarLegend = function (labels, values, colors) {
    return labels.map(function (l, i) {
      return '<span class="lg-item"><i style="background:' + ((colors && colors[i]) || PAL.cyan) + '"></i>' + l + ' <b class="mono" style="color:var(--txt);margin-left:4px">' + (values[i] == null ? '—' : Number(values[i]).toFixed(1)) + '</b></span>';
    }).join('');
  };
})();
