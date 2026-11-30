/* =============================================================================
   LIVEFLOW Quant Studio · content/script/script_engine.js
   可照拍脚本生成引擎（v1.0.0，纯 JS 零依赖，UMD）
   -----------------------------------------------------------------------------
   用法：
     <script src="js/content/script/script_templates.js"></script>
     <script src="js/content/script/script_engine.js"></script>
     var script = window.SCRIPT.generate(brief, {duration:30});
   Node：const SCRIPT = require('./script_engine.js'); SCRIPT.generate(brief, opts);

   输入 brief：量表答案（字段见 work/product_script/API_CONTRACT.md），宽容归一化：
   - 支持 {m1_product..m8_other} 规范结构、answers:{M1:...} 嵌套、扁平别名；
   - 兼容 product-survey brief_schema v1.0.0（persona/preview/face_mode/枚举素材等）；
   - 缺省字段自动用系统默认，并在 script.normalization.defaults_applied 标注。
   输出 script：meta / timeline / shots / materials_checklist / live_cta /
   predicted（brief_bridge_spec §1 pre_shoot_evaluation 同构）/ variants / compliance
   + normalization / warnings / disclaimers / brief_snapshot。

   规则（架构 §4 + optimization_playbook）：
   1) 活动确认状态决定是否写数字（仅 confirmed 且详情齐全才写价格/赠品/时间）；
   2) 直播中/预告/未定 → live_cta 三分支；
   3) 人群问题 → 钩子措辞；素材清单 → 镜头/演示方式（无素材/不露脸/只有手机/不能外拍/不能长测均有替代）；
   4) 时长 = 30s 5 段 / 60s 8 段（15/45/90 按比例缩放）；
   5) 内容形态 K1-K6 / 导流意图 A/B1/B2 由 brief 推断（可 options 覆盖）；
   6) predicted 用冻结内容因子口径（F1-F5 语义）+ K×意图 + 建议库做「拍摄前方向性评估」，
      不承诺播放/进房/成交。
   ========================================================================== */
(function (root, factory) {
  'use strict';
  var tpl = root.SCRIPT_TEMPLATES;
  if (!tpl && typeof require === 'function') {
    try { tpl = require('./script_templates.js'); } catch (e) { tpl = null; }
  }
  var api = factory(root, tpl);
  root.SCRIPT = api;
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
})(typeof window !== 'undefined' ? window : globalThis, function (root, TEMPLATES_DATA) {
  'use strict';

  var VERSION = '1.0.0';
  var SCHEMA_VERSION = '1.0.0';
  var SPEECH_CHARS_PER_SEC = 5.5;
  var SPEECH_SLACK = 1.15;
  var V1_THRESHOLDS = { S: 80.3, A: 73.2, B: 67.4, C: 64.7, D: 0 };
  var GRADE_LABEL = { S: 'S-标杆', A: 'A-优秀', B: 'B-合格', C: 'C-偏弱', D: 'D-待优化' };
  var FORM_LABEL = { K1: '利益机制型', K2: '效果证明型', K3: '教程演示型', K4: '剧情/情绪型', K5: '真人种草型', K6: '无口播纯画面型' };
  var INTENT_LABEL = { A: '强进房', B1: '弱进房-挂车', B2: '弱进房-搜索橱窗' };
  var GOAL_LABEL = { enter_room: '进房', add_cart: '挂车', preheat: '预告' };
  var LIVE_LABEL = { live: '直播中', scheduled: '预告', undetermined: '未定', none: '不直播/只挂车' };
  var ACTIVITY_LABEL = { confirmed: '已确认', undetermined: '未确认', none: '无活动' };

  /* ---------------------------------------------------------------- utils */
  function isArr(x) { return Object.prototype.toString.call(x) === '[object Array]'; }
  function isObj(x) { return x !== null && typeof x === 'object' && !isArr(x); }
  function str(x) { return x === null || x === undefined ? '' : String(x); }
  function trim(x) { return str(x).replace(/^\s+|\s+$/g, ''); }
  function num(x) { var n = Number(x); return isFinite(n) ? n : null; }
  function firstDefined() {
    for (var i = 0; i < arguments.length; i++) {
      var v = arguments[i];
      if (v !== null && v !== undefined && v !== '') { return v; }
    }
    return null;
  }
  function clamp(v, a, b) { return Math.min(b, Math.max(a, v)); }
  function round1(v) { return Math.round(v * 10) / 10; }
  function round2(v) { return Math.round(v * 100) / 100; }
  function uniq(xs) {
    var seen = {}, out = [];
    (xs || []).forEach(function (x) { var k = str(x); if (k && !seen[k]) { seen[k] = 1; out.push(x); } });
    return out;
  }
  function clone(x) { return JSON.parse(JSON.stringify(x)); }
  function charLen(s) { return str(s).split('').length; }
  function asArray(x) {
    if (x === null || x === undefined || x === '') { return []; }
    if (isArr(x)) { return x.filter(function (v) { return v !== null && v !== undefined && trim(v) !== ''; }); }
    if (isObj(x)) {
      var out = [];
      Object.keys(x).forEach(function (k) { if (x[k]) { out.push(k); } });
      return out;
    }
    return str(x).split(/[、,，;；\/|]/).map(trim).filter(function (v) { return v !== ''; });
  }
  function fnv1a(s) {
    var h = 0x811c9dc5, i;
    s = str(s);
    for (i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619) >>> 0;
    }
    return h >>> 0;
  }
  function hashHex(s) { return ('00000000' + fnv1a(s).toString(16)).slice(-8); }
  function nowIso(opts) { return (opts && opts.now) ? str(opts.now) : new Date().toISOString().replace(/\.\d+Z$/, '+00:00'); }
  function fmtSec(v) { var n = num(v); return n === null ? '0' : (Math.round(n * 10) / 10).toString(); }
  function timeLabel(a, b) { return fmtSec(a) + '-' + fmtSec(b) + 's'; }
  function cleanText(text) {
    var s = str(text);
    s = s.replace(/\{[A-Za-z_][A-Za-z0-9_]*\}/g, '');
    s = s.replace(/[ \t]+/g, ' ');
    s = s.replace(/[，,]{2,}/g, '，');
    s = s.replace(/([，。；！？])\1+/g, '$1');
    s = s.replace(/[，；、]+([。！？])/g, '$1');
    s = s.replace(/^[，。；、\s]+/, '');
    s = s.replace(/(——)[，。；、]+/g, '$1');
    s = s.replace(/[，；、]+$/, '。');
    s = s.replace(/——$/g, '。');
    return trim(s);
  }
  function splitClauses(text) {
    var out = [], cur = '', s = str(text), i, ch;
    for (i = 0; i < s.length; i++) {
      ch = s.charAt(i); cur += ch;
      if ('，。；！？—'.indexOf(ch) >= 0) { out.push(cur); cur = ''; }
    }
    if (cur) { out.push(cur); }
    return out.filter(function (c) { return trim(c) !== ''; });
  }
  function fitText(text, budget) {
    var s = cleanText(text);
    if (!s || budget <= 0) { return { text: '', trimmed: false }; }
    if (charLen(s) <= budget) { return { text: s, trimmed: false }; }
    var clauses = splitClauses(s), out = '', i, cand;
    for (i = 0; i < clauses.length; i++) {
      cand = out + clauses[i];
      if (charLen(cand) <= budget) { out = cand; } else { break; }
    }
    if (!out) { out = s.split('').slice(0, Math.max(4, budget - 1)).join(''); }
    out = cleanText(out);
    if (/[—\-]+$/.test(out)) { out = out.replace(/[—\-]+$/, '。'); }
    if (!/[。！？]$/.test(out)) { out = out.replace(/[，；、—]+$/, '') + '。'; }
    return { text: out, trimmed: true };
  }
  function fillSlots(text, ctx) {
    var s = str(text).replace(/\{([A-Za-z_][A-Za-z0-9_]*)\}/g, function (m, k) {
      var v = ctx[k];
      return v === null || v === undefined ? '' : str(v);
    });
    return cleanText(s);
  }
  function sub(text, ctx) { return fillSlots(text, ctx); }

  function ensureTemplates() {
    if (!TEMPLATES_DATA || !isArr(TEMPLATES_DATA.templates) || !TEMPLATES_DATA.templates.length) {
      throw new Error('SCRIPT_TEMPLATES 未加载：请先引入 content/script/script_templates.js');
    }
    return TEMPLATES_DATA;
  }

  /* ==========================================================================
     一、brief 归一化（问卷 schema / answers 嵌套 / 扁平别名 / facts）
     ========================================================================== */
  var CATEGORY_ALIASES = {
    foundation: ['foundation', '粉底液', '粉底', 'liquidfoundation', 'liquid_foundation', 'concealer', '遮瑕', 'base_makeup'],
    cushion: ['cushion', '气垫', '气垫bb', '气垫粉底'],
    powder: ['powder', '散粉', '蜜粉', '定妆粉', 'settingpowder'],
    primer: ['primer', '妆前', '妆前乳', '隔离', '隔离霜', 'makeupprimer']
  };
  var MATERIAL_ALIASES = {
    product: ['product', 'product_shot', '产品', '产品图', '实物', '正装', '样品', '包装', '空瓶', 'empty_bottle'],
    hand: ['hand', '手部', '上手', '试色', '手背', 'hand_demo'],
    face: ['face', 'face_demo', '真人', '出镜', '上脸', '自拍', '露脸', '半脸'],
    before_after: ['before_after', 'beforeafter', '前后', '对比', '左右脸'],
    test: ['test', 'wear_test', '实测', '测试', '持妆', '防水', '刮蹭', '实验'],
    ingredient: ['ingredient', '成分', '资料', '官方', '成分表'],
    shade: ['shade', 'swatch', '色号', '试色卡', '色卡', '色板'],
    video: ['video', '视频', '片段', '旧素材', '直播片段', '成品'],
    none: ['none', '暂无', '没有', '无', '都没', '零素材']
  };
  function normKey(x) { return trim(x).toLowerCase().replace(/[\s_\-]/g, ''); }
  function normCategory(value) {
    var k = normKey(value);
    if (!k) { return null; }
    var keys = Object.keys(CATEGORY_ALIASES), i, cat;
    for (i = 0; i < keys.length; i++) {
      cat = keys[i];
      var hit = CATEGORY_ALIASES[cat].some(function (a) { var n = normKey(a); return n === k || k.indexOf(n) >= 0; });
      if (hit) { return cat; }
    }
    return null;
  }
  function inferCategoryFromName(name) {
    var s = str(name);
    if (/气垫/.test(s)) { return 'cushion'; }
    if (/散粉|蜜粉|定妆粉/.test(s)) { return 'powder'; }
    if (/妆前|隔离/.test(s)) { return 'primer'; }
    if (/粉底|遮瑕/.test(s)) { return 'foundation'; }
    return null;
  }
  function normMaterials(list) {
    var out = [];
    asArray(list).forEach(function (item) {
      var k = normKey(item), found = null;
      Object.keys(MATERIAL_ALIASES).forEach(function (mk) {
        if (found) { return; }
        if (MATERIAL_ALIASES[mk].some(function (a) { var n = normKey(a); return n === k || k.indexOf(n) >= 0; })) { found = mk; }
      });
      if (found) { out.push(found); }
    });
    return uniq(out);
  }
  function normBool(x) {
    if (typeof x === 'boolean') { return x; }
    var k = normKey(x);
    if (!k) { return null; }
    if (['true', '1', 'yes', 'y', '是', '有', '出镜', '露脸', '可以', 'face'].indexOf(k) >= 0) { return true; }
    if (['false', '0', 'no', 'n', '否', '没有', '不露脸', '不出镜', '不可以', 'no_face', 'noface'].indexOf(k) >= 0) { return false; }
    return null;
  }
  function normActivityMode(x) {
    var k = normKey(x);
    if (!k) { return null; }
    if (k === 'true' || /确认|已定|确定|有活动|有优惠|confirmed|yes/.test(k)) { return 'confirmed'; }
    if (/未定|未确认|待定|不确定|暂未|draft|草稿|undetermined|unknown/.test(k)) { return 'undetermined'; }
    if (k === 'false' || /无活动|没有活动|暂无活动|none|no_activity/.test(k)) { return 'none'; }
    return null;
  }
  function normLiveStatus(x) {
    var k = normKey(x);
    if (!k) { return null; }
    if (/直播中|正在播|开播中|live|live_now/.test(k)) { return 'live'; }
    if (/预告|预约|即将|待开播|scheduled|preview|upcoming/.test(k)) { return 'scheduled'; }
    if (/未定|不确定|unknown|undetermined/.test(k)) { return 'undetermined'; }
    if (/不直播|没有直播|只挂车|挂车|none|add_cart/.test(k)) { return 'none'; }
    return null;
  }
  function moduleFrom(raw, answers, keys) {
    for (var i = 0; i < keys.length; i++) {
      var k = keys[i];
      if (isObj(raw[k])) { return raw[k]; }
      if (isObj(answers[k])) { return answers[k]; }
      if (isObj(raw['M' + k.replace(/^m/i, '')])) { return raw['M' + k.replace(/^m/i, '')]; }
    }
    for (var j = 0; j < keys.length; j++) {
      var kk = keys[j], vv = firstDefined(raw[kk], answers[kk]);
      if (vv !== null && !isObj(vv) && !isArr(vv)) { return { value: vv }; }
    }
    return {};
  }
  function pickFrom(mod, objKeys) {
    for (var i = 0; i < objKeys.length; i++) {
      var v = mod[objKeys[i]];
      if (v !== null && v !== undefined && v !== '') { return v; }
    }
    return null;
  }


  var HIGHLIGHT_LABELS = {
    bundle: '套装/拍一发多', gift: '赠品', price: '价格', discount: '优惠', limited: '限时',
    trial: '试用装', sample: '小样', exclusive: '直播间专属', free_shipping: '包邮'
  };
  function parseActivityText(text) {
    var s = trim(text);
    var out = { price: '', origin_price: '', gifts: [], time: '', limits: '', emphasis: '', highlights: [] };
    if (!s) { return out; }
    var m = s.match(/(?:直播价|到手价|活动价|直播间价|秒杀价|价格|只要|仅需|拍下)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(元|块)?/);
    if (m) { out.price = m[1] + ' ' + (m[2] || '元'); }
    var om = s.match(/(?:原价|平时|日常价|专柜价|划线价)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(元|块)?/);
    if (om) { out.origin_price = om[1] + ' ' + (om[2] || '元'); }
    var giftRe = /送([^，。；,;!！?？]+)/g, gm;
    while ((gm = giftRe.exec(s)) !== null) {
      var g = trim(gm[1]).replace(/^(再|还|额外)/, '');
      if (g && out.gifts.indexOf(g) < 0) { out.gifts.push(g); }
    }
    var pm = s.match(/拍一发([一二三四五六七八九十两\d]+)/);
    if (pm) { out.emphasis = '拍一发' + pm[1]; out.highlights.push('套装/拍一发多'); }
    var tm = s.match(/((?:今晚|今天|明晚|明天|后天|周[一二三四五六日天])(?:\s*\d{1,2}\s*[:：]\s*\d{2})?\s*[^，。；]*(?:开播|直播|截止|结束)?)/);
    if (tm) { out.time = trim(tm[1]); }
    var lm = s.match(/((?:前\s*\d+\s*名|每人限|限购|仅限|库存|只到|截至)[^，。；]*)/);
    if (lm) { out.limits = trim(lm[1]); }
    if (out.price) { out.highlights.push('价格'); }
    if (out.gifts.length) { out.highlights.push('赠品'); }
    if (out.time) { out.highlights.push('限时'); }
    out.highlights = uniq(out.highlights);
    return out;
  }

  function normalizeBrief(rawBrief, options) {
    var raw = isObj(rawBrief) ? rawBrief : {};
    var opts = options || {};
    var answers = isObj(raw.answers) ? raw.answers : {};
    var facts = isObj(raw.facts) ? raw.facts : {};
    var defaults = [];
    if (isArr(raw.defaulted)) { raw.defaulted.forEach(function (x) { if (trim(x)) { defaults.push(trim(x)); } }); }
    var issues = [];

    function useDefault(label, issue) {
      if (label && defaults.indexOf(label) < 0) { defaults.push(label); }
      if (issue && issues.indexOf(issue) < 0) { issues.push(issue); }
    }

    var m1 = moduleFrom(raw, answers, ['m1_product', 'm1', 'M1']);
    var m2 = moduleFrom(raw, answers, ['m2_audience', 'm2', 'M2']);
    var m3 = moduleFrom(raw, answers, ['m3_selling_point', 'm3', 'M3']);
    var m4 = moduleFrom(raw, answers, ['m4_materials', 'm4', 'M4']);
    var m5 = moduleFrom(raw, answers, ['m5_activity', 'm5', 'M5']);
    var m6 = moduleFrom(raw, answers, ['m6_live', 'm6', 'M6']);
    var m7 = moduleFrom(raw, answers, ['m7_shooting', 'm7', 'M7']);
    var m8 = moduleFrom(raw, answers, ['m8_other', 'm8', 'M8']);

    /* ---- M1 产品 ---- */
    var catRaw = firstDefined(
      raw.category, raw.category_id, raw.product_category,
      pickFrom(m1, ['category', 'category_id', 'product_category', 'cat']),
      isObj(facts.product) ? facts.product.category : null,
      m1.value
    );
    var categoryId = normCategory(catRaw);
    var productName = trim(firstDefined(
      raw.product_name, raw.product, raw.productName,
      pickFrom(m1, ['product_name', 'name', 'productName', 'title'])
    ));
    if (!categoryId) { categoryId = inferCategoryFromName(productName); }
    if (!categoryId && isObj(facts.product)) { categoryId = normCategory(facts.product.category); }
    if (!categoryId) { categoryId = 'foundation'; useDefault('品类默认=粉底液', 'brief 未给出品类，按粉底液生成，发布前请核对。'); }
    var category = TEMPLATES_DATA.categories[categoryId];
    var spec = trim(firstDefined(raw.spec, pickFrom(m1, ['spec', 'specification', 'size', 'volume'])));
    var shade = trim(firstDefined(raw.shade, raw.color, pickFrom(m1, ['shade', 'color', 'color_no', 'colorNo', 'spec_label'])));
    if (!shade && spec) { shade = spec; }
    var brand = trim(firstDefined(raw.brand, pickFrom(m1, ['brand', 'brand_name'])));
    if (!productName) { useDefault('产品名默认=“这款' + category.label + '”', 'brief 未给出产品名，脚本用“这款' + category.label + '”代称。'); }

    /* ---- M2 人群 ---- */
    var audModeRaw = normKey(firstDefined(raw.audience_mode, pickFrom(m2, ['mode', 'audience_mode', 'audience_type', 'type'])));
    var audMode = /specific|特定|新|目标|custom/.test(audModeRaw) ? 'specific' : 'existing';
    var segment = trim(firstDefined(
      raw.audience_segment, raw.segment,
      pickFrom(m2, ['segment', 'audience', 'audience_label', 'label', 'custom_audience', 'persona', 'persona_label'])
    ));
    if (!segment && isObj(m2.specific)) { segment = trim(m2.specific.label || m2.specific.audience || ''); }
    if (/^[A-Z_]+$/.test(segment) && segment.length > 1) { segment = ''; }
    var problem = trim(firstDefined(
      raw.problem, raw.audience_problem,
      pickFrom(m2, ['problem', 'pain', 'main_problem', 'issue', 'problem_label']),
      isObj(facts.audience) ? facts.audience.problem : null
    ));
    var scene = trim(firstDefined(raw.scene, pickFrom(m2, ['scene', 'usage_scene', 'occasion', 'scene_hint'])));
    if (!segment) { segment = '姐妹们'; useDefault('人群称呼默认=“姐妹们”', 'brief 未给出具体人群，钩子用通用称呼，建议补充目标人群。'); }
    if (!problem) { problem = category.pain; useDefault('人群问题默认=“' + category.pain + '”', 'brief 未给出具体问题，钩子用品类通用痛点。'); }
    if (!scene) { scene = category.scene; }

    /* ---- M3 卖点 ---- */
    var points = asArray(firstDefined(
      raw.selling_points, raw.points,
      pickFrom(m3, ['points', 'selling_points', 'point', 'core_points', 'recommend_points', 'point_labels'])
    )).slice(0, 3);
    var point = trim(firstDefined(raw.selling_point, raw.point, points[0], pickFrom(m3, ['focus']), category.point));
    if (points.length === 0) {
      if (point) { points = [point]; }
      useDefault('卖点默认=“' + point + '”', 'brief 未给出卖点，默认用品类通用卖点。');
    }
    var concern = trim(firstDefined(raw.concern, pickFrom(m3, ['concern', 'worry', 'objection', 'question'])));
    if (!concern) { concern = asArray(pickFrom(m3, ['concerns', 'concern_labels']))[0] || ''; }

    /* ---- M4 素材 ---- */
    var itemsRaw = firstDefined(
      raw.materials, raw.material_items,
      pickFrom(m4, ['items', 'materials', 'selected', 'available', 'types', 'demo_actions'])
    );
    var materialItems = normMaterials(itemsRaw);
    var materialsNone = normBool(firstDefined(raw.materials_none, pickFrom(m4, ['none', 'no_materials', 'has_none']))) === true;
    if (!materialsNone && materialItems.indexOf('none') >= 0) { materialsNone = true; }
    if (materialsNone) { materialItems = materialItems.filter(function (x) { return x !== 'none'; }); useDefault('素材=暂无（改用替代拍法）', 'brief 表示暂无素材，脚本按替代拍法生成。'); }
    var materialsLevel = materialsNone ? 'none' : (materialItems.length >= 3 ? 'rich' : (materialItems.length > 0 ? 'some' : 'unknown'));
    if (materialsLevel === 'unknown') { useDefault('素材未说明（按“只有手机+产品”可拍方案生成）', 'brief 未说明素材，按手机+产品可拍方案生成。'); }

    /* ---- M5 活动 ---- */
    var actModeRaw = firstDefined(
      raw.activity_status, raw.activity_mode,
      pickFrom(m5, ['mode', 'status', 'activity_status', 'has_activity']),
      m5.confirmed === true ? 'confirmed' : null
    );
    var actMode = normActivityMode(actModeRaw);
    var detailsRaw = firstDefined(pickFrom(m5, ['details', 'detail', 'activity_detail']), {});
    var detailsText = '';
    if (!isObj(detailsRaw) && !isArr(detailsRaw)) { detailsText = trim(detailsRaw); detailsRaw = {}; }
    else if (!isObj(detailsRaw)) { detailsRaw = {}; }
    var parsedAct = detailsText ? parseActivityText(detailsText) : null;
    var price = trim(firstDefined(detailsRaw.price, detailsRaw.price_label, m5.price, raw.price));
    var originPrice = trim(firstDefined(detailsRaw.origin_price, detailsRaw.origin_price_label, m5.origin_price, raw.origin_price));
    var gifts = asArray(firstDefined(detailsRaw.gifts, detailsRaw.gift, m5.gifts, raw.gifts));
    var actTime = trim(firstDefined(detailsRaw.time, detailsRaw.time_label, m5.time, raw.activity_time));
    var limits = trim(firstDefined(detailsRaw.limits, detailsRaw.limit, m5.limits, m5.limit, raw.limits));
    var highlights = asArray(firstDefined(m5.highlights, m5.highlights_labels, m5.benefits, raw.activity_highlights))
      .map(function (x) { return HIGHLIGHT_LABELS[normKey(x)] || trim(x); })
      .filter(function (x) { return !!x; });
    var emphasis = trim(firstDefined(m5.emphasis, m5.main_benefit, raw.emphasis));
    if (parsedAct) {
      price = price || parsedAct.price;
      originPrice = originPrice || parsedAct.origin_price;
      gifts = gifts.length ? gifts : parsedAct.gifts;
      actTime = actTime || parsedAct.time;
      limits = limits || parsedAct.limits;
      if (!emphasis) { emphasis = parsedAct.emphasis; }
      if (!highlights.length) { highlights = parsedAct.highlights; }
    }
    if (!actMode) { actMode = 'undetermined'; useDefault('活动确认状态默认=未确认（不写价格/赠品/时间数字）', 'brief 未给出活动确认状态，脚本按无数字版生成。'); }
    if (m5.number_allowed === false && actMode === 'confirmed') { actMode = 'undetermined'; useDefault('活动 number_allowed=false（不写数字）'); }
    if (m5.confirmed === false && actMode === 'confirmed') { actMode = 'undetermined'; }
    var forceActivity = firstDefined(opts.activity_mode, opts.no_activity ? 'undetermined' : null);
    if (forceActivity) {
      var fm = normActivityMode(forceActivity);
      if (fm) { actMode = fm; if (fm !== 'confirmed') { useDefault('options 指定活动未确认（无数字版）'); } }
    }
    var activityConfirmed = actMode === 'confirmed';
    if (activityConfirmed && !price && gifts.length === 0 && !actTime) {
      issues.push('活动已确认但缺少价格/赠品/时间细节：脚本按“无数字机制”生成，发布前请补充确认。');
    }
    if (actMode !== 'confirmed') { price = ''; originPrice = ''; gifts = []; actTime = ''; limits = ''; }
    if (actMode === 'none') { highlights = []; }
    if (actMode === 'confirmed' && !emphasis && highlights.length) { emphasis = highlights[0]; }
    if (actMode === 'confirmed' && !highlights.length) {
      if (price) { highlights.push('价格'); }
      if (gifts.length) { highlights.push('赠品'); }
      if (actTime) { highlights.push('限时'); }
    }

    /* ---- M6 直播 ---- */
    var liveStatus = normLiveStatus(firstDefined(
      raw.live_status, raw.live,
      pickFrom(m6, ['status', 'mode', 'live_status', 'state']),
      pickFrom(m6, ['cta_mode'])
    ));
    var liveTime = trim(firstDefined(
      raw.start_time, raw.live_time,
      pickFrom(m6, ['start_time', 'time', 'live_time', 'start'])
    ));
    var liveSpecial = trim(firstDefined(raw.live_special, pickFrom(m6, ['special', 'note', 'arrangement', 'exclusive'])));
    if (!liveStatus) { liveStatus = 'undetermined'; useDefault('直播状态默认=未定（CTA 用未定通用话术）', 'brief 未给出直播衔接状态，CTA 用未定通用话术。'); }
    if (liveStatus === 'scheduled' && !liveTime) { issues.push('直播状态=预告但未给开播时间：CTA 用“点关注+预约”通用话术，发布前请补时间。'); }
    if (opts.live_status) { var ls = normLiveStatus(opts.live_status); if (ls) { liveStatus = ls; } }

    /* ---- M7 拍摄条件 ---- */
    var onCameraRaw = firstDefined(
      raw.on_camera, raw.face,
      pickFrom(m7, ['on_camera', 'face', 'appear', 'camera_face', 'face_mode'])
    );
    var onCamera = normBool(onCameraRaw);
    if (onCamera === null) { onCamera = true; useDefault('默认真人出镜', 'brief 未说明拍摄条件，默认真人出镜（不露脸版可在变体切换）。'); }
    var restrictions = asArray(firstDefined(raw.restrictions, raw.shooting_limits, pickFrom(m7, ['restrictions', 'limits', 'limitations', 'constraints', 'constraint_labels'])));
    var props = asArray(firstDefined(raw.props, pickFrom(m7, ['props', 'tools', 'equipment'])));
    var location = trim(firstDefined(raw.location, pickFrom(m7, ['location', 'place', 'venue'])));
    var presentation = trim(firstDefined(raw.presentation, pickFrom(m7, ['presentation', 'presentation_label'])));
    var restrictionText = restrictions.join(' ') + ' ' + str(location) + ' ' + props.join(' ') + ' ' + presentation;
    var cNoFace = !!(onCamera === false || /不露脸|不出镜|不拍脸|只拍手|face_no|product_only|hands|textcard/.test(restrictionText));
    var cPhone = !!(/只有手机|一部手机|单手机|没有设备|无设备|phone/.test(restrictionText) || opts.materials_limited || opts.limited_materials);
    var cNoOutdoor = !!(/不能外拍|不外拍|不能出去|室内拍|只能室内|venue_home|venue_fixed/.test(restrictionText));
    var cShortTest = !!(/不能长时间|没时间测试|不能测太久|时间紧|不能长测|time_short/.test(restrictionText));
    var cReuse = !!(/沿用上次|复用|reuse_last/.test(restrictionText) || normBool(pickFrom(m7, ['reuse_last'])) === true);
    var cNoMaterial = !!(materialsNone || opts.materials_limited || opts.limited_materials);
    if (opts.no_face) { cNoFace = true; useDefault('options 指定不露脸版'); }
    if (cNoFace) { onCamera = false; }
    var hasFace = onCamera && !opts.no_face && !cNoFace;
    var hasShade = !!shade && shade !== category.label;
    var hasIngredient = materialItems.indexOf('ingredient') >= 0;
    var hasExistingVideo = !!(materialItems.indexOf('video') >= 0 || cReuse);
    var canLongTest = !cShortTest;

    /* ---- M8 时长/风格/must-never ---- */
    var durationRaw = firstDefined(
      raw.duration, raw.duration_pref, raw.duration_seconds,
      pickFrom(m8, ['duration', 'duration_pref', 'length']),
      isObj(raw.limits) && isObj(raw.limits.duration) ? raw.limits.duration.seconds : null,
      isObj(facts.prefs) ? facts.prefs.duration : null
    );
    var duration = null;
    if (durationRaw !== null) {
      var dk = normKey(durationRaw), dn = num(str(durationRaw).replace(/[^0-9.]/g, ''));
      if (dn && dn >= 10 && dn <= 180) { duration = Math.round(dn); }
      else if (/60/.test(dk)) { duration = 60; }
      else if (/30/.test(dk)) { duration = 30; }
    }
    if (!duration) {
      duration = (activityConfirmed && materialsLevel === 'rich' && points.length >= 2) ? 60 : 30;
      useDefault('时长默认=' + duration + 's（brief 未指定或选“自动”）', 'brief 未指定时长，默认 ' + duration + ' 秒版。');
    }
    if (duration !== 30 && duration !== 60 && duration !== 15 && duration !== 45 && duration !== 90) {
      duration = duration < 45 ? 30 : 60;
    }
    // options.duration 优先于 brief（前端切 30/60s 时立即生效）
    var optDur = num(opts.duration);
    if (optDur && [15, 30, 45, 60, 90].indexOf(optDur) >= 0) { duration = optDur; }
    else if (opts.duration === 'auto') { duration = (activityConfirmed && materialsLevel === 'rich' && points.length >= 2) ? 60 : 30; }
    var style = trim(firstDefined(raw.style, raw.content_style, raw.style_pref, pickFrom(m8, ['style', 'tone', 'content_style', 'form', 'style_label'])));
    var mustInclude = asArray(firstDefined(raw.must_include, raw.must, pickFrom(m8, ['must_include', 'must', 'required_content'])));
    var neverInclude = asArray(firstDefined(raw.never_include, raw.never, raw.must_not, pickFrom(m8, ['never_include', 'never', 'forbidden_content'])));

    /* ---- 目标 / 形态 / 意图 ---- */
    var goalRaw = firstDefined(opts.goal, raw.goal, raw.target, pickFrom(m6, ['goal']), pickFrom(m8, ['goal']));
    var gk = normKey(goalRaw), goal = null;
    if (/add_cart|挂车|小黄车|商品卡|下单/.test(gk)) { goal = 'add_cart'; }
    else if (/preheat|预告|预热|预约/.test(gk)) { goal = 'preheat'; }
    else if (/enter_room|进房|进直播间|直播/.test(gk)) { goal = 'enter_room'; }
    if (!goal) { goal = liveStatus === 'none' ? 'add_cart' : 'enter_room'; }
    if (!goalRaw) { useDefault('目标默认=' + GOAL_LABEL[goal] + '（brief 未指定，按直播状态推断）'); }

    var formRaw = firstDefined(opts.content_form, opts.form, raw.content_form, raw.archetype, pickFrom(m8, ['form', 'archetype']));
    var form = formRaw ? normForm(formRaw) : null;
    var formScores = scoreForms(style, materialItems, activityConfirmed, hasFace, materialsLevel, highlights, goal, categoryId);
    if (!form) {
      form = topForm(formScores);
      useDefault('内容形态默认=' + form + ' ' + FORM_LABEL[form] + '（按风格/素材/活动推断）');
    }

    var intentRaw = firstDefined(opts.intent, raw.intent);
    var intent = intentRaw ? normIntent(intentRaw) : null;
    if (!intent) {
      if (goal === 'add_cart') { intent = /搜索|橱窗|search|window/.test(normKey(style)) ? 'B2' : 'B1'; }
      else if (goal === 'preheat') { intent = 'A'; }
      else if (liveStatus === 'live' || liveStatus === 'scheduled') { intent = 'A'; }
      else if (actMode === 'none') { intent = 'B2'; }
      else { intent = 'B1'; }
      useDefault('导流意图默认=' + intent + ' ' + INTENT_LABEL[intent] + '（按目标/直播状态推断）');
    }

    return {
      category: { id: category.id, label: category.label, pain: category.pain, point: category.point, scene: category.scene },
      product: { name: productName, brand: brand, spec: spec, shade: shade },
      audience: { mode: audMode, segment: segment, problem: problem, scene: scene, summary: segment + '·' + problem },
      selling_points: points, point: point, concern: concern,
      materials: { items: materialItems, none: materialsNone, level: materialsLevel },
      activity: {
        mode: actMode, confirmed: activityConfirmed, highlights: highlights, emphasis: emphasis,
        details: { price: price, origin_price: originPrice, gifts: gifts, time: actTime, limits: limits }
      },
      live: { status: liveStatus, start_time: liveTime, special: liveSpecial },
      shooting: {
        on_camera: onCamera, face: hasFace, location: location, props: props, restrictions: restrictions,
        can_long_test: canLongTest, has_ingredient: hasIngredient,
        has_existing_video: hasExistingVideo, has_shade: hasShade
      },
      duration: duration, duration_source: durationRaw === null ? 'default' : 'brief',
      style: style, goal: goal, form: form, intent: intent,
      must_include: mustInclude, never_include: neverInclude,
      constraints: {
        no_face: cNoFace, phone_only: cPhone, no_outdoor: cNoOutdoor, short_test: cShortTest,
        no_material: cNoMaterial, no_activity: !activityConfirmed
      },
      form_scores: formScores, raw: raw,
      defaults_applied: defaults, issues: issues
    };
  }

  function normForm(x) {
    var s = normKey(x).toUpperCase();
    if (/^K[1-6]$/.test(s)) { return s; }
    if (s.indexOf('K1') >= 0 || /机制|优惠|利益/.test(s)) { return 'K1'; }
    if (s.indexOf('K2') >= 0 || /证明|效果|测评|review|compare|对比/.test(s)) { return 'K2'; }
    if (s.indexOf('K3') >= 0 || /教程|演示|教学|lecture/.test(s)) { return 'K3'; }
    if (s.indexOf('K4') >= 0 || /剧情|情绪|故事|story/.test(s)) { return 'K4'; }
    if (s.indexOf('K5') >= 0 || /种草|真人|分享|vlog|friend/.test(s)) { return 'K5'; }
    if (s.indexOf('K6') >= 0 || /纯画面|无口播|字幕/.test(s)) { return 'K6'; }
    return null;
  }
  function normIntent(x) {
    var s = normKey(x).toUpperCase();
    if (s === 'A' || s === 'B1' || s === 'B2') { return s; }
    if (/强进房/.test(s)) { return 'A'; }
    if (/挂车/.test(s)) { return 'B1'; }
    if (/橱窗|搜索/.test(s)) { return 'B2'; }
    return null;
  }
  function scoreForms(style, materialItems, activityConfirmed, hasFace, materialsLevel, highlights, goal, categoryId) {
    var s = normKey(style);
    var scores = { K1: 0.5, K2: 1.0, K3: 0.5, K4: 0.4, K5: 0.6, K6: 0.4 };
    function bump(k, v) { scores[k] += v; }
    if (/机制|优惠|福利|大促|价格|赠品|利益|促销/.test(s)) { bump('K1', 4); }
    if (/测评|对比|实测|效果|实验|证明|review|compare/.test(s)) { bump('K2', 4); }
    if (/教程|教学|步骤|干货|怎么用|上妆手法|lecture/.test(s)) { bump('K3', 4); }
    if (/剧情|情绪|故事|情景|段子|story/.test(s)) { bump('K4', 3); }
    if (/种草|自用|分享|真人|vlog|日常|friend/.test(s)) { bump('K5', 3); }
    if (/纯画面|无口播|字幕|bgm/.test(s)) { bump('K6', 4); }
    if (activityConfirmed && highlights.length >= 2) { bump('K1', 2); }
    if (materialItems.indexOf('before_after') >= 0 || materialItems.indexOf('test') >= 0) { bump('K2', 2.5); }
    if (materialItems.indexOf('ingredient') >= 0) { bump('K2', 0.8); }
    if (materialItems.length === 0 || materialsLevel === 'none') { bump('K6', 0.5); }
    if (hasFace) { bump('K5', 1); }
    if (goal === 'add_cart') { bump('K1', 0.6); }
    if (goal === 'preheat') { bump('K1', 0.4); }
    if (categoryId === 'powder' || categoryId === 'primer') { bump('K3', 0.4); }
    return scores;
  }
  function topForm(scores) {
    var best = 'K2', bestV = -1;
    ['K1', 'K2', 'K3', 'K4', 'K5', 'K6'].forEach(function (k) { if (scores[k] > bestV) { bestV = scores[k]; best = k; } });
    return best;
  }
  function classCandidates(scores) {
    var keys = ['K1', 'K2', 'K3', 'K4', 'K5', 'K6'], max = 0, exps = {}, sum = 0;
    keys.forEach(function (k) { max = Math.max(max, scores[k]); });
    keys.forEach(function (k) { exps[k] = Math.exp((scores[k] - max) * 1.1); sum += exps[k]; });
    return keys.map(function (k) { return { K: k, prob: round2(exps[k] / sum) }; })
      .sort(function (a, b) { return b.prob - a.prob; }).slice(0, 4);
  }

  /* ==========================================================================
     二、模板匹配 / 选择
     ========================================================================== */
  function activeTags(b, opts) {
    var tags = [];
    if (b.constraints.no_face) { tags.push('no_face'); }
    if (b.constraints.no_material) { tags.push('no_material'); }
    if (b.constraints.phone_only) { tags.push('phone_only'); }
    if (b.constraints.no_outdoor) { tags.push('no_outdoor'); }
    if (b.constraints.short_test) { tags.push('short_test'); }
    if (!b.activity.confirmed) { tags.push('no_activity'); }
    if (b.live.status === 'live') { tags.push('live'); }
    if (b.live.status === 'scheduled') { tags.push('preheat'); }
    if (b.live.status === 'undetermined') { tags.push('undetermined'); }
    return tags;
  }
  function templateCompatible(t, b, tags) {
    if (t.forms[0] !== '*' && t.forms.indexOf(b.form) < 0) { return false; }
    if (t.intents[0] !== '*' && t.intents.indexOf(b.intent) < 0) { return false; }
    if (t.goals[0] !== '*' && t.goals.indexOf(b.goal) < 0) { return false; }
    if (t.categories[0] !== '*' && t.categories.indexOf(b.category.id) < 0) { return false; }
    if (t.numeric && !b.activity.confirmed) { return false; }
    var d = b.activity.details, i, need;
    for (i = 0; i < t.needs.length; i++) {
      need = t.needs[i];
      if ((need === 'face' || need === 'self_use') && !b.shooting.face) { return false; }
      if (need === 'price' && !(b.activity.confirmed && d.price)) { return false; }
      if (need === 'origin_price' && !(b.activity.confirmed && d.origin_price)) { return false; }
      if (need === 'gift' && !(b.activity.confirmed && d.gifts.length)) { return false; }
      if (need === 'time' && !(b.activity.confirmed && d.time)) { return false; }
      if (need === 'limit' && !(b.activity.confirmed && d.limits)) { return false; }
      if (need === 'shade' && !b.shooting.has_shade) { return false; }
      if (need === 'ingredient' && !b.shooting.has_ingredient) { return false; }
      if (need === 'transcript' && !b.shooting.has_existing_video) { return false; }
      if (need === 'outdoor' && b.constraints.no_outdoor) { return false; }
      if (need === 'studio' && b.constraints.phone_only) { return false; }
      if (need === 'long_test' && !b.shooting.can_long_test) { return false; }
    }
    for (i = 0; i < t.avoids.length; i++) {
      if (tags.indexOf(t.avoids[i]) >= 0) { return false; }
    }
    return true;
  }
  function scoreTemplate(t, b, tags, seg, slotIdx, seed) {
    var score = t.priority * 10 + t.strength * 6;
    if (t.forms[0] === '*') { score += 2; } else { score += 6; }
    if (t.categories[0] !== '*') { score += 5; }
    if (t.goals[0] !== '*') { score += 4; }
    if (b.materials.level === 'none' && t.simple) { score += 9; }
    if (b.materials.level === 'none' && t.needs.length) { score -= t.needs.length * 3; }
    if (b.constraints.no_face && t.tags.indexOf('no_face_safe') >= 0) { score += 6; }
    if (b.constraints.phone_only && t.tags.indexOf('phone_safe') >= 0) { score += 6; }
    if (b.constraints.no_material && t.tags.indexOf('no_material_safe') >= 0) { score += 6; }
    if (b.constraints.short_test && t.tags.indexOf('short_test_safe') >= 0) { score += 6; }
    if (b.live.status === 'live' && t.tags.indexOf('live') >= 0) { score += 8; }
    if (b.live.status === 'scheduled' && t.tags.indexOf('preheat') >= 0) { score += 8; }
    if (b.live.status === 'undetermined' && (t.tags.indexOf('undetermined') >= 0 || t.tags.indexOf('no_activity_safe') >= 0)) { score += 6; }
    if (!b.activity.confirmed && t.tags.indexOf('no_activity_safe') >= 0) { score += 5; }
    return { score: score, tie: fnv1a(str(seed) + '|' + seg.id + '|' + slotIdx + '|' + t.id) % 10000 };
  }
  function pickTemplate(kind, seg, b, tags, usedIds, slotIdx, seed) {
    var pool = TEMPLATES_DATA.templates.filter(function (t) {
      return t.kind === kind && templateCompatible(t, b, tags);
    });
    if (!pool.length) { return null; }
    var scored = pool.map(function (t) { return { t: t, s: scoreTemplate(t, b, tags, seg, slotIdx, seed) }; });
    scored.sort(function (a, c) {
      if (c.s.score !== a.s.score) { return c.s.score - a.s.score; }
      if (a.s.tie !== c.s.tie) { return a.s.tie - c.s.tie; }
      return a.t.id < c.t.id ? -1 : 1;
    });
    for (var i = 0; i < scored.length; i++) {
      if (usedIds.indexOf(scored[i].t.id) < 0) { usedIds.push(scored[i].t.id); return scored[i].t; }
    }
    return scored[0].t;
  }

  /* ==========================================================================
     三、分秒时间轴 / 台词 / 画面
     ========================================================================== */
  var FALLBACK_LINES = {
    S1: '先别划走，这条视频把话说清楚',
    S2: '{product}重点就一个卖点：{point}',
    S3: '现在看画面，效果直接给你看',
    S4: '机制以直播间为准，合适再拍',
    S5: '点左下角进直播间，我按你的情况讲清楚',
    S6: '点关注加预约，开播会提醒你',
    S7: '谁适合谁不适合，我一次讲清楚',
    S8: '点左下角进直播间，我按你的情况讲清楚'
  };
  function buildSlotContext(b) {
    var c = b.category, d = b.activity.details;
    return {
      product: b.product.name || ('这款' + c.label),
      category: c.label, brand: b.product.brand || '',
      audience: b.audience.segment || '姐妹们',
      pain: b.audience.problem || c.pain,
      point: b.point || c.point,
      shade: b.shooting.has_shade ? b.product.shade : '按肤质选色号',
      scene: b.audience.scene || c.scene,
      price: d.price || '', origin_price: d.origin_price || '',
      gifts: d.gifts.join('、') || '', time: d.time || '', limit: d.limits || '',
      live_time: b.live.start_time || '开播时间',
      special: b.live.special || '直播间见',
      emphasis: b.activity.emphasis || '',
      duration: b.duration
    };
  }
  function composeVoice(templates, budget, ctx, segId) {
    var lines = [], remaining = budget, i, t, filled, allowance, fitted, left;
    for (i = 0; i < templates.length; i++) {
      t = templates[i];
      left = templates.length - i;
      if (lines.length && remaining < 12) { break; }
      allowance = Math.max(12, Math.floor(remaining / left));
      filled = sub(t.text, ctx);
      if (!filled) { continue; }
      fitted = fitText(filled, Math.min(allowance, remaining));
      if (!fitted.text || (lines.length && charLen(fitted.text) < 8)) { continue; }
      lines.push({ text: fitted.text, template_id: t.id, trimmed: fitted.trimmed });
      remaining -= charLen(fitted.text);
    }
    if (!lines.length) {
      lines.push({ text: fitText(sub(FALLBACK_LINES[segId] || '{product}看这里', ctx), budget).text, template_id: 'fallback', trimmed: true });
    }
    return { voice: cleanText(lines.map(function (l) { return l.text; }).join('')), lines: lines };
  }
  function buildVisualSteps(templates, seg, ctx, budgetSteps) {
    var steps = [];
    templates.forEach(function (t) {
      var list = (t.vsteps && t.vsteps.length) ? t.vsteps : (t.visual ? [t.visual] : []);
      list.forEach(function (v) {
        var filled = sub(v, ctx);
        if (filled && steps.length < budgetSteps) { steps.push(filled); }
      });
    });
    while (steps.length < budgetSteps) { steps.push(sub(seg.default_action, ctx)); }
    return steps.slice(0, Math.max(1, budgetSteps));
  }
  function subtitleFor(templates, seg, ctx) {
    var out = '';
    for (var i = 0; i < templates.length && !out; i++) { out = sub(templates[i].subtitle || '', ctx); }
    if (!out) {
      var map = {
        S1: '{audience}看这条', S2: '{point}', S3: '现场看效果', S4: '机制以直播间为准',
        S5: '点左下角进直播间', S6: '点关注加预约', S7: '谁适合谁不适合', S8: '点左下角进直播间'
      };
      out = sub(map[seg.id] || '{product}', ctx);
    }
    var chars = out.split('');
    if (chars.length > 12) { out = chars.slice(0, 12).join('').replace(/[，。；、！？]$/, ''); }
    return out;
  }
  function resolveStructure(duration) {
    var S = TEMPLATES_DATA.structures;
    if (duration === 30) { return { base: 30, scale: 1, segs: S[30] }; }
    if (duration === 60) { return { base: 60, scale: 1, segs: S[60] }; }
    var base = duration < 45 ? 30 : 60;
    return { base: base, scale: duration / base, segs: S[base] };
  }
  function buildTimeline(b, opts, seed) {
    var resolved = resolveStructure(b.duration), structure = resolved.segs, scale = resolved.scale;
    var ctx = buildSlotContext(b), tags = activeTags(b, opts), usedIds = [];
    var timeline = [], totalChars = 0, totalSec = 0;
    structure.forEach(function (rawSeg) {
      var seg = {
        id: rawSeg.id, name: rawSeg.name, purpose: rawSeg.purpose,
        start: round1(rawSeg.start * scale), end: round1(rawSeg.end * scale),
        kinds: rawSeg.kinds, count: rawSeg.count, visual_steps: rawSeg.visual_steps,
        shot_size: rawSeg.shot_size, camera: rawSeg.camera, transition: rawSeg.transition,
        tips: rawSeg.tips, overlay: rawSeg.overlay, default_action: rawSeg.default_action
      };
      var seconds = round1(seg.end - seg.start);
      var slack = seg.id === 'S1' ? 1.6 : ((seg.id === 'S5' || seg.id === 'S8') ? 1.3 : 1.15);
      var minBudget = seg.id === 'S1' ? 24 : ((seg.id === 'S5' || seg.id === 'S8') ? 16 : 12);
      var hardBudget = Math.max(minBudget, Math.round(seconds * SPEECH_CHARS_PER_SEC * slack));
      var picked = [], slotIdx, kind, t;
      for (slotIdx = 0; slotIdx < seg.count; slotIdx++) {
        kind = seg.kinds[slotIdx % seg.kinds.length];
        t = pickTemplate(kind, seg, b, tags, usedIds, slotIdx, seed);
        if (t) { picked.push(t); }
      }
      if (!picked.length) {
        t = pickTemplate('proof', seg, b, tags, usedIds, 0, seed);
        if (t) { picked.push(t); }
      }
      var voice = composeVoice(picked, hardBudget, ctx, seg.id);
      var steps = buildVisualSteps(picked, seg, ctx, seg.visual_steps);
      var subtitle = subtitleFor(picked, seg, ctx);
      var tips = seg.tips.slice(0);
      if (b.constraints.no_face) { tips.push('不露脸：只拍手部/产品/局部，字幕承担信息'); }
      if (b.constraints.phone_only) { tips.push('单手机：固定支架 + 靠窗自然光，别手持走动'); }
      if (b.constraints.short_test) { tips.push('不能长测：只做 30 秒内小测试，口播说明是短时演示'); }
      if (b.constraints.no_material) { tips.push('无素材：产品图 + 字幕 + 官方资料，避免空镜拖时长'); }
      if (b.constraints.no_outdoor) { tips.push('不能外拍：白墙/梳妆台一角即可，清空杂色'); }
      tips = uniq(tips).slice(0, 5);
      var anyNumeric = picked.some(function (x) { return x.numeric; });
      var overlay = seg.overlay;
      if (!b.activity.confirmed) { overlay = '机制以直播间为准（未确认不写价格/赠品/时间）'; }
      else if (anyNumeric) { overlay = '活动信息贴片（价格/赠品/时间与口播一致）'; }
      var per = seconds / Math.max(1, steps.length);
      var stepObjs = steps.map(function (desc, i) {
        return {
          no: i + 1, desc: desc,
          start: round1(seg.start + per * i), end: round1(seg.start + per * (i + 1)),
          time: timeLabel(seg.start + per * i, seg.start + per * (i + 1)),
          duration_s: round1(per), shot_size: seg.shot_size, camera: seg.camera
        };
      });
      var segment = {
        id: seg.id, name: seg.name, start: seg.start, end: seg.end, start_label: timeLabel(seg.start, seg.end),
        duration_s: seconds, purpose: seg.purpose,
        visual: {
          shot_size: seg.shot_size, camera: seg.camera,
          action: steps.join('；'), steps: stepObjs, props: [],
          subtitle: subtitle, frame_hint: seg.tips[0] || ''
        },
        voiceover: voice.voice,
        subtitle: subtitle,
        shooting_tips: tips,
        transition: seg.transition,
        overlay: overlay,
        voiceover_chars: charLen(voice.voice),
        budget_chars: hardBudget,
        pace_note: charLen(voice.voice) > Math.round(seconds * SPEECH_CHARS_PER_SEC) ? '语速需偏快：建议再删减一句或延长本段时间' : '',
        voiceover_parts: voice.lines,
        template_ids: picked.map(function (x) { return x.id; }),
        key_points: uniq([b.point, b.audience.problem, b.shooting.has_shade ? b.product.shade : '', b.activity.emphasis])
          .filter(function (x) { return !!x; }).slice(0, 3)
      };
      totalChars += charLen(voice.voice);
      totalSec += seconds;
      timeline.push(segment);
    });
    return { timeline: timeline, usedIds: usedIds, totalChars: totalChars, totalSec: totalSec, ctx: ctx };
  }

  /* ==========================================================================
     四、镜头清单
     ========================================================================== */
  function buildShots(timeline, b, opts, pickedBySegment) {
    var shots = [], seq = 1;
    timeline.forEach(function (seg) {
      var picked = pickedBySegment[seg.id] || [];
      var person = '产品/无人（可空镜）';
      var aiFill = '可用产品图/AI 补图 + 字幕';
      if (picked.some(function (t) { return t.needs.indexOf('face') >= 0 || t.needs.indexOf('self_use') >= 0; })) {
        person = '真人出镜/半脸局部'; aiFill = '需实拍（AI 不可替代）';
      } else if (picked.some(function (t) { return t.needs.indexOf('hand') >= 0; })) {
        person = '手部特写'; aiFill = '需实拍（手部动作）';
      } else if (seg.id === 'S3' || seg.id === 'S4') {
        person = b.shooting.face ? '真人/半脸局部' : '产品 + 手部（不露脸）';
        aiFill = '需实拍或已有素材';
      }
      seg.visual.steps.forEach(function (step) {
        shots.push({
          seq: seq++, segment_id: seg.id, segment_name: seg.name,
          time: step.time, start: step.start, end: step.end, duration_s: step.duration_s,
          name: seg.name + '·镜头 ' + step.no, desc: step.desc,
          shot_size: step.shot_size, camera: step.camera, props: [],
          person: person, ai_fill: aiFill,
          reuse: b.shooting.has_existing_video ? '可复用已有素材/直播片段' : '新拍',
          template_ids: seg.template_ids
        });
      });
    });
    return shots;
  }

  /* ==========================================================================
     五、素材清单（含“暂无→替代方案”，永不空）
     ========================================================================== */
  function buildMaterials(timeline, b, opts, pickedBySegment) {
    var MA = TEMPLATES_DATA.materials;
    var needKeys = ['product', 'phone', 'location', 'live_info'];
    var optional = {};
    Object.keys(pickedBySegment).forEach(function (segId) {
      pickedBySegment[segId].forEach(function (t) {
        t.needs.forEach(function (n) {
          if (n === 'face' || n === 'self_use') { optional.face = true; }
          if (n === 'hand') { optional.hand = true; }
          if (n === 'shade') { optional.shade = true; }
          if (n === 'ingredient') { optional.ingredient = true; }
          if (n === 'test' || n === 'long_test') { optional.test = true; }
        });
        if (/对比|左脸|右脸|半脸|前后/.test(t.visual + ' ' + (t.vsteps || []).join(' '))) { optional.before_after = true; }
        if (/纸巾|喷水|刮蹭|测试/.test(t.text + ' ' + t.visual)) { optional.test = true; }
        if (/价格|到手|赠品|送|限时/.test(t.text)) { optional.activity_proof = true; }
      });
    });
    if (b.shooting.face) { needKeys.push('face'); }
    if (b.shooting.has_existing_video) { optional.video = true; }
    Object.keys(optional).forEach(function (k) { if (needKeys.indexOf(k) < 0) { needKeys.push(k); } });
    var itemsSet = b.materials.items;
    var availableMap = {
      product: true, phone: true, location: true,
      live_info: b.live.status === 'live' || !!b.live.start_time,
      face: b.shooting.face, hand: itemsSet.indexOf('hand') >= 0,
      before_after: itemsSet.indexOf('before_after') >= 0, test: itemsSet.indexOf('test') >= 0,
      ingredient: itemsSet.indexOf('ingredient') >= 0,
      shade: itemsSet.indexOf('shade') >= 0 || b.shooting.has_shade,
      video: itemsSet.indexOf('video') >= 0, props: b.shooting.props.length > 0,
      activity_proof: b.activity.confirmed
    };
    var requiredSet = { product: true, phone: true, location: true, live_info: b.live.status !== 'none' };
    if (b.activity.confirmed) { requiredSet.activity_proof = true; }
    var checklist = needKeys.map(function (key) {
      var meta = MA[key] || { key: key, label: key, type: '其他', fallback: '暂无→用现有素材替代' };
      var available = !!availableMap[key];
      return {
        key: key, item: meta.label, type: meta.type || '其他',
        required: !!requiredSet[key], available: available,
        status: available ? '已有/可直接拍' : '暂无→用替代方案',
        fallback: meta.fallback, note: available ? '' : '按 fallback 执行即可，不必等齐素材',
        tags: meta.tags || []
      };
    });
    var missing = checklist.filter(function (c) { return !c.available; });
    return {
      items: checklist,
      summary: {
        total: checklist.length, available: checklist.length - missing.length, missing: missing.length,
        missing_items: missing.map(function (c) { return c.item; }),
        alternatives: missing.map(function (c) { return { need: c.item, alternative: c.fallback }; }),
        note: missing.length ? '有 ' + missing.length + ' 项素材缺失：按“暂无→替代方案”拍，不阻塞出片。' : '素材齐备，按清单准备即可。'
      }
    };
  }

  /* ==========================================================================
     六、直播进房引导（三分支）
     ========================================================================== */
  function buildLiveCta(b, opts, ctx, seed) {
    var tags = activeTags(b, opts);
    var status = b.live.status === 'none' ? 'undetermined' : b.live.status;
    var branchLabel = { live: '直播中·立即进房', scheduled: '预告·开播时间+预约', undetermined: '未定·通用进房' };
    function linesFor(branch, limit) {
      var wantTags = branch === 'live' ? ['live'] : (branch === 'scheduled' ? ['preheat'] : ['undetermined', 'no_activity_safe']);
      var pool = TEMPLATES_DATA.templates.filter(function (t) {
        if (t.kind !== 'cta') { return false; }
        if (t.forms[0] !== '*' && t.forms.indexOf(b.form) < 0) { return false; }
        if (!templateCompatible(t, b, tags)) { return false; }
        return t.tags.some(function (x) { return wantTags.indexOf(x) >= 0; });
      });
      if (!pool.length) { pool = TEMPLATES_DATA.templates.filter(function (t) { return t.kind === 'cta' && templateCompatible(t, b, tags); }); }
      pool = pool.map(function (t) { return { t: t, s: scoreTemplate(t, b, tags, { id: 'CTA' }, 0, seed + branch) }; });
      pool.sort(function (a, c) { return (c.s.score - a.s.score) || (a.s.tie - c.s.tie); });
      var lines = [];
      for (var i = 0; i < pool.length && lines.length < (limit || 2); i++) {
        var filled = sub(pool[i].t.text, ctx);
        if (filled) { lines.push(filled); }
      }
      if (!lines.length) {
        lines.push(branch === 'live' ? '点左下角进直播间，我按你的情况讲清楚。'
          : branch === 'scheduled' ? '点关注加预约，开播第一时间提醒你。'
            : '点左下角进直播间，具体以直播间为准，合适再拍。');
      }
      return lines;
    }
    function branchObj(branch, when) {
      var overlayMap = {
        live: '左下角箭头 + “进直播间” + 直播中贴片',
        scheduled: '{live_time} 开播时间贴片 + “预约”按钮',
        undetermined: '左下角箭头 + “进直播间”，不写具体时间'
      };
      return {
        branch: branch, label: branchLabel[branch], lines: linesFor(branch, 2),
        overlay: sub(overlayMap[branch], ctx), when: when,
        note: branch === 'live' ? '口播 + 手势指向左下角，结尾不要拖沓'
          : branch === 'scheduled' ? '开播时间必须真实；未确定时间不要写具体时间'
            : '不写具体开播时间/价格，引导“进直播间看实时机制”'
      };
    }
    var branches = {
      live: branchObj('live', '直播中'),
      scheduled: branchObj('scheduled', '预告场次（开播时间明确）'),
      undetermined: branchObj('undetermined', '直播状态未定或只有挂车')
    };
    var active = branches[status] || branches.undetermined;
    if (b.goal === 'add_cart') {
      active = {
        branch: status, label: '挂车·小黄车直达', lines: active.lines.slice(0),
        overlay: '左下角小黄车入口贴片 + 价格（确认后）',
        when: '不依赖直播的挂车视频',
        note: '挂车视频也建议保留“进直播间看更多”二次引导'
      };
      if (!b.activity.confirmed) { active.lines = ['点左下角小黄车看详情，价格以页面为准，合适再拍。']; }
    }
    var numbersUsed = new RegExp(TEMPLATES_DATA.activity_number_pattern).test(active.lines.join(' '));
    return {
      status: status, status_label: LIVE_LABEL[status] || status,
      branch_label: active.label, active: active, branches: branches,
      primary_line: active.lines[0],
      strategy: '机制一句 → 进房指令一句 → 时间/专属福利一句（三件套）',
      compliance_notes: [
        '不承诺效果/成交/进房，只做进房引导',
        '价格/赠品/时间必须与直播间一致，否则属价格误导',
        b.activity.confirmed ? '活动已确认：发布前再核对一次价格/赠品/时间' : '活动未确认：视频中不得出现价格/赠品/时间数字',
        '不使用“最/第一/100%/保证”等绝对化或保证性表述'
      ],
      numbers_used: numbersUsed,
      activity_confirm_required: !b.activity.confirmed
    };
  }

  /* ==========================================================================
     七、predicted：拍摄前内容侧评估（brief_bridge_spec §1 同构）
     ========================================================================== */
  function evaluateCore(b, opts, timeline, pickedBySegment) {
    var allPicked = [];
    Object.keys(pickedBySegment).forEach(function (k) { allPicked = allPicked.concat(pickedBySegment[k]); });
    var proofT = allPicked.filter(function (t) { return t.kind === 'proof'; });
    var ctaT = allPicked.filter(function (t) { return t.kind === 'cta'; });
    var hookT = allPicked.filter(function (t) { return t.kind === 'hook'; });
    var proofTypes = uniq(proofT.reduce(function (acc, t) { return acc.concat(t.needs); }, []));
    var demoCount = proofT.length;
    var hookStrength = hookT.length ? hookT.reduce(function (s, t) { return s + t.strength; }, 0) / hookT.length : 1;
    var ctaStrength = ctaT.length ? ctaT.reduce(function (s, t) { return s + t.strength; }, 0) / ctaT.length : 1;
    var audienceSpecific = !!trim(b.audience.segment) && b.audience.segment !== '姐妹们' && !!trim(b.audience.problem);
    var hasPain = !!trim(b.audience.problem);
    var hasSubtitle = timeline.some(function (s) { return !!s.subtitle; });
    var pointsCount = b.selling_points.length;
    var confirmed = b.activity.confirmed, d = b.activity.details;
    var liveKnown = b.live.status === 'live' || b.live.status === 'scheduled';

    var S1 = clamp(Math.round(22 + hookStrength * 9 + (audienceSpecific ? 12 : 0) + (hasPain ? 8 : 0) + (hasSubtitle ? 5 : 0) + (b.form === 'K2' || b.form === 'K1' ? 3 : 0)), 0, 100);
    var S2 = clamp(Math.round(30 + (b.product.name ? 14 : 0) + Math.min(3, pointsCount) * 8 + (b.shooting.has_shade ? 8 : 0) + (b.materials.level === 'rich' ? 8 : 0) + (b.form === 'K2' || b.form === 'K5' ? 4 : 0)), 0, 100);
    var S3 = clamp(Math.round(25 + demoCount * 14 + proofTypes.length * 5 + (confirmed ? 12 : 0) + (d.gifts.length ? 4 : 0) + (proofTypes.indexOf('test') >= 0 || proofTypes.indexOf('long_test') >= 0 ? 6 : 0)), 0, 100);
    var S4 = clamp(Math.round(25 + ctaStrength * 12 + (liveKnown ? 15 : 0) + (confirmed ? 10 : 0) + (b.live.special ? 5 : 0) + (b.live.start_time ? 5 : 0)), 0, 100);
    var shootQuality = clamp(Math.round(30 + (b.materials.level === 'rich' ? 20 : b.materials.level === 'some' ? 12 : 0) + (b.shooting.face ? 12 : 0) + (b.materials.items.indexOf('before_after') >= 0 ? 10 : 0) + (b.materials.items.indexOf('test') >= 0 ? 6 : 0) + (b.constraints.phone_only ? -8 : 0) + (b.constraints.no_material ? -10 : 0) + (b.constraints.short_test ? -5 : 0)), 0, 100);
    var factors = {
      hook: S1,
      pain: clamp(Math.round(35 + (hasPain ? 30 : 0) + (audienceSpecific ? 20 : 0) + (b.category.pain === b.audience.problem ? 5 : 0)), 0, 100),
      proof: clamp(Math.round(25 + proofTypes.length * 12 + demoCount * 8 + (b.materials.level === 'rich' ? 10 : 0) + (b.shooting.face ? 4 : 0)), 0, 100),
      mechanism: clamp(Math.round(20 + (confirmed ? 30 : 0) + (d.price ? 10 : 0) + (d.gifts.length ? 10 : 0) + (d.time ? 8 : 0) + (d.limits ? 5 : 0) + (liveKnown ? 7 : 0)), 0, 100),
      cta: S4
    };
    var stageStrength = { S1_hook: S1, S2_product: S2, S3_proof_mech: S3, S4_cta: S4 };
    var predictedScore = Math.round(0.8 * factors.hook + 0.2 * shootQuality);
    var grade = predictedScore >= V1_THRESHOLDS.S ? 'S' : predictedScore >= V1_THRESHOLDS.A ? 'A' : predictedScore >= V1_THRESHOLDS.B ? 'B' : predictedScore >= V1_THRESHOLDS.C ? 'C' : 'D';
    var profile = {
      category: b.category.label,
      audience_problem: b.audience.segment + '·' + b.audience.problem,
      core_selling_point: b.point,
      materials: b.materials.items.slice(0),
      offer: {
        types: b.activity.highlights.slice(0), confirmed: confirmed,
        price: confirmed ? d.price : '', gift: confirmed ? d.gifts.join('、') : '', time: confirmed ? d.time : ''
      },
      live_link: b.live.status === 'live' ? 'live_now' : b.live.status === 'scheduled' ? 'preview' : 'undecided',
      shooting: { face: b.constraints.no_face ? 'no_face' : 'solo', limits: b.shooting.restrictions.slice(0) },
      duration_pref: b.duration
    };
    var strengths = [], gaps = [];
    function addStrength(dim, why) { if (strengths.length < 4) { strengths.push({ dim: dim, why: why }); } }
    function addGap(dim, why, severity) { gaps.push({ dim: dim, why: why, severity: severity }); }
    if (factors.hook >= 60) { addStrength('hook', '前 3 秒有点名人群与问题，钩子不弱'); }
    if (audienceSpecific) { addStrength('pain', '人群与问题具体，容易让对的人停下来'); }
    if (factors.proof >= 55) { addStrength('proof', '脚本安排了可验证的证明时刻（' + (proofTypes.length ? proofTypes.join('/') : '演示') + '）'); }
    if (confirmed && (d.price || d.gifts.length)) { addStrength('mechanism', '活动信息已确认，机制可以写清楚'); }
    if (liveKnown) { addStrength('cta', '直播衔接明确，CTA 有具体进房指引'); }
    if (factors.hook < 55) { addGap('hook', '前 3 秒还可以更具体：点名人群 + 一个问题/利益', 'P0'); }
    if (factors.pain < 55) { addGap('pain', '人群画像偏泛，钩子和适配信息难打准', 'P1'); }
    if (factors.proof < 55) { addGap('proof', '证明力偏弱：至少补 1 个可验证画面（上脸/对比/测试）', 'P0'); }
    if (!confirmed) { addGap('mechanism', '活动信息未确认：脚本不写数字，进房理由偏弱', 'P1'); }
    if (factors.mechanism < 45 && confirmed) { addGap('mechanism', '机制信息不全（价格/赠品/时间/限制），购买理由不足', 'P1'); }
    if (factors.cta < 55) { addGap('cta', '进房引导偏弱：补“机制一句+进房指令+时间/专属”三件套', 'P0'); }
    if (!b.shooting.has_shade && (b.category.id === 'foundation' || b.category.id === 'cushion')) { addGap('proof', '缺色号/肤质适配信息，用户对号入座难', 'P2'); }
    if (b.constraints.no_face) { addGap('proof', '不露脸：证明方式受限，建议手部/局部/产品特写组合', 'P2'); }
    if (b.constraints.no_material) { addGap('proof', '无素材：镜头全靠新拍，建议先拍 3 个必备镜头', 'P1'); }
    if (gaps.length < 3) { addGap('cta', '结尾可以再加一句“进直播间报视频”的专属理由', 'P2'); }
    var advice = buildAdvice(b, factors, gaps, buildSlotContext(b));
    return {
      version: '1.0.0',
      model_ref: 'brief_bridge_spec v1 · frozen content factors (F1-F5 语义) + K×意图 + advice_library',
      basis: 'rule_mapping',
      profile: profile,
      class_candidates: classCandidates(b.form_scores),
      class_primary: { K: b.form, label: FORM_LABEL[b.form] },
      intent: { id: b.intent, label: INTENT_LABEL[b.intent] },
      stage_strength: stageStrength,
      factors: factors,
      factor_model_ids: {
        hook: 'F1_hook', pain: 'F1_hook/F2_proof(人群问题明确度)', proof: 'F2_proof',
        mechanism: 'F3_mechanism', cta: 'F5_structure/S4'
      },
      predicted_v1: {
        score: predictedScore, grade: grade, grade_label: GRADE_LABEL[grade],
        confidence: 'low', basis: 'rule_mapping',
        note: '方向性估算（计划 vs 实拍会不同），不是效果预测，不承诺播放/进房/成交'
      },
      strengths: strengths.slice(0, 4),
      gaps: gaps.slice(0, 6),
      advice: advice, advice_count: advice.length,
      consistency_note: '拍摄前评估基于计划脚本；拍摄后 L1-L6 诊断基于实际视频，维度/建议口径一致，可对读，分数不要求相同。',
      disclaimer: 'predicted 为内容侧方向性评估（规则映射），不承诺效果、进房或成交；实际以投放与直播数据为准。'
    };
  }

  function buildAdvice(b, factors, gaps, ctx) {
    var pool = (TEMPLATES_DATA.advice_pool || []);
    var gapDims = {};
    gaps.forEach(function (g) { if (!gapDims[g.dim]) { gapDims[g.dim] = g.severity; } });
    function conditionOk(a) {
      if (a.condition === 'no_face') { return b.constraints.no_face; }
      if (a.condition === 'no_material') { return b.constraints.no_material; }
      if (a.condition === 'phone_only') { return b.constraints.phone_only; }
      if (a.condition === 'shade') { return !b.shooting.has_shade && (b.category.id === 'foundation' || b.category.id === 'cushion'); }
      if (a.condition === 'mechanism') { return !b.activity.confirmed || factors.mechanism < 60; }
      if (a.condition === 'cta') { return factors.cta < 75; }
      if (a.condition === 'proof') { return factors.proof < 70; }
      return true;
    }
    var filtered = pool.filter(conditionOk);
    var pOrder = { P0: 0, P1: 1, P2: 2 };
    filtered.sort(function (x, y) {
      var px = gapDims[x.dims[0]] === 'P0' ? 0 : gapDims[x.dims[0]] === 'P1' ? 1 : 2;
      var py = gapDims[y.dims[0]] === 'P0' ? 0 : gapDims[y.dims[0]] === 'P1' ? 1 : 2;
      return (px - py) || (pOrder[x.priority] - pOrder[y.priority]);
    });
    var out = [];
    filtered.forEach(function (a) {
      if (out.length >= 8) { return; }
      var rewrite = a.rewrite || '';
      if (a.rewrite_scheduled && b.live.status === 'scheduled') { rewrite = a.rewrite_scheduled; }
      out.push({
        id: a.id, priority: a.priority, title: a.title, plain: a.plain, basis: a.basis,
        fix: a.fix, rewrite_example: fillSlots(rewrite, ctx), why_it_works: a.why,
        expected_gain_range: a.gain, confidence: a.confidence, stage: a.stage,
        category: b.category.label, library_ref: a.library_ref
      });
    });
    var generic = [
      { id: 'SA-gen-11', priority: 'P2', stage: '全片', title: '成片前做一次声画对读', plain: '口播说的卖点，画面要同步给证据。', basis: 'F5 结构：声画一致', fix: '逐句对齐台词与画面，没有画面对应的句子删掉。', why: '观众信“看到的”，不同步会削弱证明力。', gain: '+1~3 分（方向性）', confidence: '中', library_ref: 'playbook#S6' },
      { id: 'SA-gen-12', priority: 'P2', stage: 'S5', title: '拍完再诊断一次，计划 vs 实际对读', plain: '脚本是计划，拍完上传视频用同一套维度诊断，能看出差在哪。', basis: '一致性验收：拍摄前评估与拍摄后诊断同口径', fix: '拍完导入“我的视频”做 L1-L6 诊断，对比 predicted 的强弱项。', why: '用同一框架复盘，知道下一次改哪里。', gain: '持续优化（方向性）', confidence: '中', library_ref: 'brief_bridge_spec §3' },
      { id: 'SA-gen-13', priority: 'P2', stage: 'S1', title: '发布前再读一遍合规', plain: '绝对化/保证性表述和未确认活动数字是常见违规点。', basis: '广告法与平台规则', fix: '删掉“最/第一/100%/保证/永久”，活动未确认不写价格。', why: '合规是导流内容能持续投放的前提。', gain: '合规风险降低', confidence: '高', library_ref: 'playbook + compliance' }
    ];
    for (var gi = 0; gi < generic.length && out.length < 5; gi++) {
      var g = generic[gi];
      out.push({
        id: g.id, priority: g.priority, title: g.title, plain: g.plain, basis: g.basis, fix: g.fix,
        rewrite_example: '', why_it_works: g.why, expected_gain_range: g.gain, confidence: g.confidence,
        stage: g.stage, category: b.category.label, library_ref: g.library_ref
      });
    }
    return out.slice(0, 8);
  }

  /* ==========================================================================
     八、合规检查
     ========================================================================== */
  function checkCompliance(b, opts, timeline, liveCta) {
    var rules = TEMPLATES_DATA.compliance_rules;
    var bannedHits = [], exaggerationHits = [], activityHits = [], neverHits = [];
    var texts = [];
    timeline.forEach(function (seg) { texts.push({ segment_id: seg.id, text: seg.voiceover + ' ' + seg.subtitle + ' ' + seg.overlay }); });
    if (liveCta.branches) {
      Object.keys(liveCta.branches).forEach(function (k) {
        liveCta.branches[k].lines.forEach(function (ln) { texts.push({ segment_id: 'CTA:' + k, text: ln }); });
      });
    }
    texts.push({ segment_id: 'CTA:active', text: liveCta.active.lines.join(' ') });
    var numRe = new RegExp(TEMPLATES_DATA.activity_number_pattern, 'g');
    var activitySegs = b.duration >= 60 ? ['S5', 'S6', 'S8'] : ['S4', 'S5'];
    texts.forEach(function (item) {
      rules.forEach(function (rule) {
        var hit = null;
        (rule.terms || []).forEach(function (term) {
          if (!hit && item.text.indexOf(term) >= 0) { hit = { term: term, rule_id: rule.id }; }
        });
        (rule.patterns || []).forEach(function (p) {
          if (hit) { return; }
          try {
            var m = new RegExp(p, 'g').exec(item.text);
            if (m) { hit = { term: m[0], rule_id: rule.id }; }
          } catch (e) { /* 忽略非法规则 */ }
        });
        if (hit) {
          var entry = {
            rule_id: rule.id, severity: rule.severity, label: rule.label,
            term: hit.term, text: item.text, segment_id: item.segment_id, note: rule.note
          };
          if (rule.severity === 'blocker') { bannedHits.push(entry); } else { exaggerationHits.push(entry); }
        }
      });
      if (!b.activity.confirmed) {
        var nums = item.text.match(numRe);
        var isActivitySeg = activitySegs.indexOf(item.segment_id) >= 0 || item.segment_id.indexOf('CTA') === 0;
        if (nums && isActivitySeg) {
          activityHits.push({
            rule_id: 'activity_unconfirmed_number', segment_id: item.segment_id,
            numbers: nums.slice(0, 5), text: item.text,
            note: '活动未确认：机制/CTA 段不得出现价格/赠品/时间等数字'
          });
        } else if (nums && !isActivitySeg) {
          exaggerationHits.push({
            rule_id: 'number_in_proof', segment_id: item.segment_id, numbers: nums.slice(0, 5),
            term: nums.slice(0, 5).join('/'),
            text: item.text, severity: 'warning',
            note: '数字仅可使用客户已确认的产品事实；核对后发布'
          });
        }
      }
    });
    var allText = texts.map(function (t) { return t.text; }).join('\n');
    (b.never_include || []).forEach(function (term) {
      if (term && allText.indexOf(term) >= 0) { neverHits.push({ term: term, severity: 'blocker', note: '命中“禁止出现”内容' }); }
    });
    var mustMissing = (b.must_include || []).filter(function (term) { return term && allText.indexOf(term) < 0; });
    var blockers = [], warnings = [];
    bannedHits.forEach(function (h) {
      blockers.push({ id: 'banned:' + h.rule_id, level: 'blocker', message: '命中' + h.label + '：“' + h.term + '”', segment_id: h.segment_id, fix: h.note });
    });
    activityHits.forEach(function (h) {
      blockers.push({ id: 'activity_number', level: 'blocker', message: '活动未确认，但' + h.segment_id + ' 段出现数字：' + h.numbers.join('/'), segment_id: h.segment_id, fix: '删除数字或先确认活动信息' });
    });
    neverHits.forEach(function (h) {
      blockers.push({ id: 'never_include', level: 'blocker', message: '命中禁止内容：“' + h.term + '”', segment_id: '', fix: '删除该内容' });
    });
    mustMissing.forEach(function (term) {
      blockers.push({ id: 'must_include_missing', level: 'blocker', message: '必须内容未出现：“' + term + '”', segment_id: '', fix: '把该内容写进台词或字幕' });
    });
    exaggerationHits.forEach(function (h) {
      warnings.push({ id: 'warn:' + h.rule_id, level: 'warning', message: '慎用表述：“' + h.term + '”', segment_id: h.segment_id, fix: h.note });
    });
    if (b.activity.confirmed && !b.activity.details.price && b.activity.details.gifts.length === 0 && !b.activity.details.time) {
      warnings.push({ id: 'activity_details_missing', level: 'warning', message: '活动已确认但缺少价格/赠品/时间细节，脚本未写数字', segment_id: 'S4', fix: '补充活动详情后可启用数字版机制' });
    }
    if (b.live.status === 'scheduled' && !b.live.start_time) {
      warnings.push({ id: 'live_time_missing', level: 'warning', message: '预告但未给开播时间：CTA 使用通用预约话术', segment_id: 'CTA', fix: '补充开播时间后重新生成' });
    }
    return {
      status_activity: b.activity.mode, activity_confirmed: b.activity.confirmed,
      activity_confirm_required: !b.activity.confirmed,
      checked: { texts: texts.length, chars: charLen(allText) },
      banned_hits: bannedHits, exaggeration_hits: exaggerationHits,
      activity_number_hits: activityHits, never_include_hits: neverHits,
      must_include_missing: mustMissing,
      blockers: blockers, warnings: warnings,
      passed: blockers.length === 0,
      disclaimers: TEMPLATES_DATA.disclaimers.slice(0)
    };
  }

  /* ==========================================================================
     九、难度 / 制作时间
     ========================================================================== */
  function assessProduction(b, timeline, shots) {
    var score = 2, reasons = [];
    if (b.shooting.face) { score += 1; reasons.push('需要真人出镜'); }
    if (b.constraints.no_face) { score -= 1; reasons.push('不露脸：只需手部/产品/局部'); }
    var demo = b.materials.items.indexOf('before_after') >= 0 || b.materials.items.indexOf('test') >= 0;
    if (demo) { score += 1; reasons.push('需要对比/测试演示'); }
    if (!b.constraints.no_outdoor && /外景|户外|门店|室外/.test(b.shooting.location)) { score += 1; reasons.push('需要外景'); }
    if (b.duration >= 60) { score += 1; reasons.push('60 秒版镜头更多'); }
    if (b.constraints.phone_only) { score -= 1; reasons.push('只有手机：设备简化'); }
    if (b.constraints.no_material) { score += 1; reasons.push('无现成素材：全部新拍'); }
    if (b.constraints.short_test) { score -= 1; reasons.push('不能长时间测试：演示简化'); }
    if (b.materials.items.length >= 4) { score -= 1; reasons.push('已有较多素材可复用'); }
    score = clamp(score, 1, 5);
    var level = score <= 2 ? '低' : score === 3 ? '中' : '高';
    if (!reasons.length) { reasons.push('单机位、产品为主，难度低'); }
    var minutes = 20 + shots.length * 4 + (b.shooting.face ? 10 : 0) + (demo ? 15 : 0) + (b.duration >= 60 ? 10 : 0) + (b.constraints.no_material ? 15 : 0) - (b.constraints.phone_only ? 5 : 0);
    minutes = Math.max(20, Math.round(minutes));
    return {
      score: score, level: level, reasons: reasons,
      production_time: {
        minutes_min: Math.round(minutes * 0.8), minutes_max: Math.round(minutes * 1.3),
        label: '约 ' + Math.round(minutes * 0.8) + '–' + Math.round(minutes * 1.3) + ' 分钟（含拍摄+简单剪辑）'
      }
    };
  }

  /* ==========================================================================
     十、核心生成
     ========================================================================== */
  function normalizeOptions(options) {
    var o = isObj(options) ? clone(options) : {};
    if (o.limited_materials || o.materials_limited) { o.materials_limited = true; }
    if (o.noActivity || o.no_activity_numbers) { o.no_activity = true; }
    if (o.noFace) { o.no_face = true; }
    return o;
  }
  function baseSeed(briefRaw, opts) {
    if (opts && opts.seed !== undefined && opts.seed !== null && opts.seed !== '') { return str(opts.seed); }
    try { return hashHex(JSON.stringify(briefRaw || {})); } catch (e) { return '0'; }
  }
  function generateCore(brief, opts) {
    var b = normalizeBrief(brief, opts);
    var seedBase = baseSeed(brief, opts);
    var built = buildTimeline(b, opts, seedBase);
    var byId = {};
    TEMPLATES_DATA.templates.forEach(function (t) { byId[t.id] = t; });
    var pickedBySegment = {};
    built.timeline.forEach(function (seg) {
      pickedBySegment[seg.id] = seg.template_ids.map(function (id) { return byId[id]; }).filter(Boolean);
    });
    var shots = buildShots(built.timeline, b, opts, pickedBySegment);
    var materials = buildMaterials(built.timeline, b, opts, pickedBySegment);
    var liveCta = buildLiveCta(b, opts, built.ctx, seedBase);
    var predicted = evaluateCore(b, opts, built.timeline, pickedBySegment);
    var compliance = checkCompliance(b, opts, built.timeline, liveCta);
    var production = assessProduction(b, built.timeline, shots);
    var totalSec = built.timeline.reduce(function (s, seg) { return s + seg.duration_s; }, 0);
    var totalChars = built.timeline.reduce(function (s, seg) { return s + seg.voiceover_chars; }, 0);
    var titleBase = b.product.name || ('这款' + b.category.label);
    var title = (b.audience.segment !== '姐妹们' ? b.audience.segment + '｜' : '') + titleBase + ' · ' + b.duration + ' 秒' + GOAL_LABEL[b.goal] + '脚本';
    var meta = {
      title: title,
      goal: GOAL_LABEL[b.goal], goal_id: b.goal,
      duration_s: b.duration, duration_label: b.duration + ' 秒',
      content_form: { id: b.form, label: FORM_LABEL[b.form] },
      intent: { id: b.intent, label: INTENT_LABEL[b.intent] },
      category: { id: b.category.id, label: b.category.label },
      product: { name: b.product.name, brand: b.product.brand, spec: b.product.spec, shade: b.product.shade },
      audience: { mode: b.audience.mode, segment: b.audience.segment, problem: b.audience.problem, scene: b.audience.scene, summary: b.audience.segment + '·' + b.audience.problem },
      live_status: { id: b.live.status, label: LIVE_LABEL[b.live.status], start_time: b.live.start_time },
      activity_status: { id: b.activity.mode, label: ACTIVITY_LABEL[b.activity.mode], confirmed: b.activity.confirmed },
      difficulty: { level: production.level, score: production.score, reasons: production.reasons },
      production_time: production.production_time,
      shoot_style: b.constraints.no_face ? '不露脸（手部/局部/产品）' : '真人出镜/半脸可',
      voice_metrics: { total_chars: totalChars, total_seconds: totalSec, chars_per_sec: round2(totalChars / Math.max(1, totalSec)) },
      template_count: TEMPLATES_DATA.templates.length,
      segments: built.timeline.length, version: VERSION
    };
    return {
      brief: b, meta: meta, timeline: built.timeline, shots: shots,
      materials_checklist: materials, live_cta: liveCta, predicted: predicted,
      compliance: compliance, ctx: built.ctx, seedBase: seedBase
    };
  }

  /* ==========================================================================
     十一、变体
     ========================================================================== */
  function variantOverrides(baseOpts, id) {
    var o = {};
    Object.keys(baseOpts || {}).forEach(function (k) { o[k] = baseOpts[k]; });
    if (id === 'v30') { o.duration = 30; }
    if (id === 'v60') { o.duration = 60; }
    if (id === 'no_activity') { o.no_activity = true; }
    if (id === 'no_face') { o.no_face = true; }
    if (id === 'limited_materials') { o.materials_limited = true; }
    o.seed = str(baseOpts && baseOpts.seed !== undefined && baseOpts.seed !== null ? baseOpts.seed : '') + '|' + id;
    return o;
  }
  function miniScript(brief, opts, id, label, description) {
    var o = variantOverrides(opts, id);
    var core = generateCore(brief, o);
    return {
      id: id, label: label, description: description, available: true, applicable: true,
      meta: {
        duration_s: core.meta.duration_s, goal: core.meta.goal, goal_id: core.meta.goal_id,
        content_form: core.meta.content_form, intent: core.meta.intent,
        difficulty: core.meta.difficulty, production_time: core.meta.production_time,
        activity_status: core.meta.activity_status
      },
      timeline: core.timeline, live_cta: core.live_cta,
      compliance: core.compliance, predicted: core.predicted, diff: []
    };
  }
  function buildVariants(brief, opts, base) {
    var b = base.brief, out = [];
    var otherDur = b.duration === 60 ? 'v30' : 'v60';
    var v = miniScript(brief, opts, otherDur, b.duration === 60 ? '30 秒精简版' : '60 秒扩展版', '按同一 brief 生成 ' + (b.duration === 60 ? '30' : '60') + ' 秒版时间轴');
    v.diff = ['时长：' + (b.duration === 60 ? '60→30' : '30→60') + ' 秒', '段落数：' + (b.duration === 60 ? '8→5' : '5→8')];
    out.push(v);
    var noAct = miniScript(brief, opts, 'no_activity', '无活动数字版', '机制/CTA 不写价格/赠品/时间，适合活动未确认');
    noAct.applicable = b.activity.confirmed || b.activity.mode === 'undetermined';
    noAct.diff = b.activity.confirmed
      ? ['机制段：删除价格/赠品/时间数字', 'CTA：改为“以直播间实时为准”', '合规：活动确认状态标记为未确认']
      : ['当前活动本就未确认：已是无数字版', '可选：活动确认后切换主版'];
    out.push(noAct);
    var noFace = miniScript(brief, opts, 'no_face', '不露脸版', '手部/局部/产品特写替代真人出镜');
    noFace.applicable = b.shooting.face || !b.constraints.no_face;
    noFace.diff = b.shooting.face
      ? ['镜头：真人出镜 → 手部/半脸局部/产品特写', '钩子：改用「不露脸也能看效果」类表达', '拍摄难度降低']
      : ['当前已是无需真人出镜版本'];
    out.push(noFace);
    var lm = miniScript(brief, opts, 'limited_materials', '素材受限版', '只有手机/无素材/不能外拍时的替代拍法');
    lm.diff = [
      '素材：只用产品实物+手机+干净背景，不依赖对比/测试素材',
      '证明：改为手部试色/产品特写+字幕证据',
      '镜头数减少，单机位可完成'
    ];
    out.push(lm);
    return out;
  }

  /* ==========================================================================
     十二、对外 API
     ========================================================================== */
  function buildMissingInfo(b) {
    var out = [];
    if (!b.product.name) { out.push('产品名/品牌'); }
    if (b.audience.segment === '姐妹们') { out.push('目标人群'); }
    if (!b.shooting.has_shade && (b.category.id === 'foundation' || b.category.id === 'cushion')) { out.push('色号/规格'); }
    if (!b.activity.confirmed) { out.push('活动信息（价格/赠品/时间/限制）'); }
    if (b.live.status !== 'live' && !b.live.start_time) { out.push('开播时间'); }
    if (b.materials.level === 'unknown') { out.push('可拍素材清单'); }
    return out;
  }
  function generate(brief, options) {
    ensureTemplates();
    var opts = normalizeOptions(options);
    var core = generateCore(brief, opts);
    var b = core.brief;
    var scriptId = 'scr_' + hashHex(core.seedBase + '|' + JSON.stringify({
      duration: b.duration, form: b.form, intent: b.intent, goal: b.goal,
      no_face: b.constraints.no_face, no_activity: !b.activity.confirmed,
      limited_materials: b.constraints.no_material, category: b.category.id
    }) + '|' + VERSION);
    var briefSnapshot = {
      category: b.category, product: b.product, audience: b.audience,
      selling_points: b.selling_points, point: b.point, concern: b.concern,
      materials: b.materials, activity: b.activity, live: b.live, shooting: b.shooting,
      duration: b.duration, style: b.style, goal: b.goal, form: b.form, intent: b.intent,
      must_include: b.must_include, never_include: b.never_include, constraints: b.constraints
    };
    var script = {
      schema_version: SCHEMA_VERSION,
      engine: {
        name: 'script_engine', version: VERSION, mode: 'template', language: 'zh-CN',
        generated_by: 'local_template_engine', template_count: TEMPLATES_DATA.templates.length,
        template_version: TEMPLATES_DATA.version
      },
      script_id: scriptId,
      generated_at: nowIso(opts),
      brief_id: str(firstDefined(b.raw.brief_id, b.raw.briefId, b.raw.id, '')),
      meta: core.meta,
      timeline: core.timeline,
      shots: core.shots,
      materials_checklist: core.materials_checklist,
      live_cta: core.live_cta,
      predicted: core.predicted,
      variants: [],
      compliance: core.compliance,
      normalization: {
        defaults_applied: b.defaults_applied, issues: b.issues,
        missing_info: buildMissingInfo(b),
        inferred: {
          goal: b.goal, content_form: b.form, intent: b.intent,
          duration: b.duration, activity_status: b.activity.mode,
          live_status: b.live.status, form_scores: b.form_scores
        }
      },
      warnings: uniq((function () {
        var ws = b.issues.slice(0);
        core.compliance.blockers.forEach(function (x) { ws.push(x.message); });
        return ws;
      })()),
      disclaimers: TEMPLATES_DATA.disclaimers.slice(0),
      brief_snapshot: briefSnapshot
    };
    script.variants = buildVariants(brief, opts, core);
    return script;
  }
  function regenerate(brief, options) {
    ensureTemplates();
    var opts = normalizeOptions(options);
    var section = opts.section || opts.sections || 'all';
    var script = generate(brief, opts);
    script.regenerated_section = section;
    script.regenerated_at = nowIso(opts);
    return script;
  }
  function evaluate(input, options) {
    ensureTemplates();
    var opts = normalizeOptions(options);
    if (isObj(input) && isArr(input.timeline) && input.meta) {
      var core = generateCore(input.brief_snapshot || {}, opts);
      var out = clone(core.predicted);
      out.source = 'evaluate(script)';
      out.script_id = input.script_id || '';
      out.script_meta = input.meta || null;
      return out;
    }
    var script = generate(input || {}, opts);
    var res = clone(script.predicted);
    res.source = 'evaluate(brief)';
    res.script_id = script.script_id;
    return res;
  }
  function selfTest() {
    var checks = [], pass = 0;
    function ck(name, fn) {
      var ok = false, err = '';
      try { ok = !!fn(); } catch (e) { err = e && e.message ? e.message : String(e); }
      checks.push({ name: name, pass: ok, error: err });
      if (ok) { pass++; }
    }
    var probe = {
      m1_product: { category: 'foundation', product_name: '测试粉底液' },
      m2_audience: { mode: 'specific', segment: '黄黑皮', problem: '下午卡粉斑驳' },
      m3_selling_point: { points: ['持妆不暗沉'] },
      m4_materials: { items: ['product', 'hand', 'before_after'] },
      m5_activity: { mode: 'undetermined' },
      m6_live: { status: 'unknown' },
      m7_shooting: { on_camera: true },
      m8_other: { duration: 30, style: 'review' }
    };
    var now = '2026-11-06T00:00:00+08:00';
    var s = generate(probe, { now: now, seed: 1 });
    ck('30s 五段', function () { return s.timeline.length === 5; });
    ck('分秒起点 0 终点 30', function () { return s.timeline[0].start === 0 && s.timeline[4].end === 30; });
    ck('分秒不重叠', function () {
      for (var i = 1; i < s.timeline.length; i++) { if (s.timeline[i].start < s.timeline[i - 1].end) { return false; } }
      return true;
    });
    ck('每段有台词/画面/字幕', function () {
      return s.timeline.every(function (x) { return x.voiceover && x.visual && x.visual.action && x.subtitle; });
    });
    ck('字幕≤12字', function () { return s.timeline.every(function (x) { return charLen(x.subtitle) <= 12; }); });
    ck('镜头清单非空', function () { return s.shots.length >= 5; });
    ck('素材清单有替代方案', function () { return s.materials_checklist.items.every(function (x) { return !!x.fallback; }); });
    ck('活动未确认无数字', function () { return s.compliance.activity_number_hits.length === 0 && !s.compliance.activity_confirmed; });
    ck('CTA 三分支', function () { return !!s.live_cta.branches.live && !!s.live_cta.branches.scheduled && !!s.live_cta.branches.undetermined; });
    ck('predicted 有建议≥5', function () { return s.predicted.advice.length >= 5; });
    ck('变体≥4', function () { return s.variants.length >= 4; });
    ck('模板数≥60', function () { return TEMPLATES_DATA.templates.length >= 60; });
    var s60 = generate(probe, { duration: 60, seed: 1, now: now });
    ck('60s 八段', function () { return s60.timeline.length === 8; });
    ck('60s 终点 60', function () { return s60.timeline[7].end === 60; });
    var confirmed = clone(probe);
    confirmed.m5_activity = { mode: 'confirmed', details: { price: '119', origin_price: '149', gifts: ['替换装', '粉扑'], time: '今晚 20:00-24:00', limits: '每人限 1 件' } };
    var sc = generate(confirmed, { seed: 1, now: now });
    ck('活动确认后有数字机制', function () { return /119|替换装/.test(JSON.stringify(sc.timeline)); });
    var noFace = clone(probe); noFace.m7_shooting = { on_camera: false };
    var snf = generate(noFace, { seed: 1, now: now });
    ck('不露脸版可生成', function () { return snf.timeline.length === 5 && snf.meta.shoot_style.indexOf('不露脸') >= 0; });
    return { ok: pass === checks.length, pass: pass, total: checks.length, checks: checks };
  }

  return {
    version: VERSION, schema_version: SCHEMA_VERSION,
    generate: generate, regenerate: regenerate, evaluate: evaluate,
    normalizeBrief: normalizeBrief, selfTest: selfTest,
    templateCount: function () { ensureTemplates(); return TEMPLATES_DATA.templates.length; },
    stats: function () { ensureTemplates(); return TEMPLATES_DATA.stats(); },
    categories: TEMPLATES_DATA ? TEMPLATES_DATA.categories : {},
    thresholds: V1_THRESHOLDS,
    labels: { form: FORM_LABEL, intent: INTENT_LABEL, goal: GOAL_LABEL, live: LIVE_LABEL, activity: ACTIVITY_LABEL, grade: GRADE_LABEL },
    structures: function () { ensureTemplates(); return TEMPLATES_DATA.structures; },
    checkCompliance: checkCompliance
  };
});
