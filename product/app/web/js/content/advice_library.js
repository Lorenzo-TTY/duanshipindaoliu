/* =============================================================================
   LIVEFLOW Quant Studio · content/advice_library.js
   优化建议库 v0.2（最终目标 ≥60 条；本文件分两段写入，结构一次定稿）
   -----------------------------------------------------------------------------
   内容（产品架构 v1.1 §2-L4 / §3）：
   - 每条建议：标题 / 问题（通俗）/ 专业依据 / 具体改法（时间窗·画面·台词）/
     before→after 改写示例 / 为什么有效（通俗+专业）/ 预计提升区间与置信度 /
     适用类别与意图 / 参考好案例 fid。
   - 生成函数 buildAdvice(analysis, opts)：≥8 条（默认最多 12）、P0/P1/P2 排序、
     去重、按类别/意图匹配、由分析结果触发生成。
   - 输入兼容两种形状：
     (a) 产品前端归一化对象：{fid, dei:{score,tier,coverage,mode}, class:{archetype:{primary},intent:{primary}},
         dimensions:[{id,score}], indicators:[{id,score,available}], content_factors:[{id,score}],
         features:{text,visual}, stage_timeline}；
     (b) skill score_v2 原始 JSON：{video_id,class:{id,intent_id},dei:{...},dimensions[],indicators[],
         content_factors[],flags[],confidence}。
   - 纯 JS 零依赖；可在 <script> 里直接用，也可 node require 自检。
   导出：window.ADVICE = { items, buildAdvice, ... }；window.buildAdvice = ADVICE.buildAdvice
   ========================================================================== */
(function (root, factory) {
  'use strict';
  var api = factory();
  root.ADVICE = api;
  root.buildAdvice = api.buildAdvice;
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  var VERSION = '0.2.0';
  var MODEL_VERSION = '2.0.0-frozen';
  var UPDATED_AT = '2026-11-06';

  var STAGE_LABELS = {
    S1: '钩子（0–3s）', S2: '产品介绍', S3: 'CTA 机制', S4: '进房引导',
    VIS: '画面', ALL: '全片/结构'
  };
  var PRIORITY_LABELS = { P0: 'P0 立改', P1: 'P1 提升', P2: 'P2 加分' };
  var PRIORITY_RANK = { P0: 0, P1: 1, P2: 2 };
  var DIM_NAMES = { 'D-A': '导流份额', 'D-B': '引流效率', 'D-C': '规模与承接', 'D-D': '流量能力' };
  var DIM_GLOSS = { 'D-A': 'dim_da', 'D-B': 'dim_db', 'D-C': 'dim_dc', 'D-D': 'dim_dd' };
  var DEFAULT_GAIN_BASIS = '基于 54 条样本的内容-维度弱相关（ρ≈0.3–0.5）与规则库经验的方向性估算；非因果承诺，实际提升受投放/承接/场次影响。';

  /* ======================================================================
     建议卡片（trigger 说明）：
       {kind:'feature', feature, op, value}     文本/画面特征阈值
       {kind:'dim', dim, op, value}             效果维度阈值
       {kind:'factor', factor, op, value}       内容因子阈值（缺因子时用特征换算）
       {kind:'archetype', in:[...]}             内容形态
       {kind:'intent', in:[...]}                导流意图（B 家族可传 'B'）
       {kind:'tier', in:[...]}                  分档
       {kind:'flag', code}                      数据标记
       {kind:'missing', indicator}              指标缺失
       {kind:'always'}                          始终命中（仅 fallback 用）
       {kind:'all', of:[trigger,...]}           全部满足
       {kind:'any', of:[trigger,...]}           任一满足
     applies：{archetypes:['*'] 或 [...], intents:['*'] 或 [...]}
     fallback:true 的条目只在命中数不足 min 时补足，不参与常规匹配。
     ====================================================================== */
  var items = [
    /* ------------------------------------------------------- S1 钩子 */
    {
      id: 'S1-01', stage: 'S1', category: '钩子', dimensionId: 'D-D', basePriority: 'P0',
      title: '前 3 秒太「平」，没说清对谁有用',
      trigger: { kind: 'feature', feature: 'hook_strength', op: '<=', value: 1 },
      issuePlain: '开头 3 秒只是平铺直叙（比如「今天给大家介绍一款粉底」），没有点名人群、没有具体问题或利益，观众没有停下来的理由。',
      issuePro: '专业依据：钩子强度 0–1（0 无/弱，1 平铺直叙但相关）；健康钩子占比 5%–15%。钩子主要影响曝光（D-D），不直接决定导流效率，所以别为钩子牺牲后段证明。',
      evidenceHint: '看 0–3s 首帧与开场口播：有没有具体人群、具体问题、具体结果。',
      howTo: {
        window: '0–3 秒',
        visual: '首帧直接给结果或冲突画面（半边脸对比/上妆前后/产品特写+大字），不要用空镜、logo 或自我介绍开场。',
        script: '「黄黑皮下午就斑驳卡粉的，这条一定要看完——我拿它做了 8 小时半边脸实测。」'
      },
      rewrite: {
        before: '「今天给大家推荐一款很好用的粉底液。」',
        after: '「黄黑皮下午就斑驳卡粉的，这条一定要看完：我拿它做了 8 小时半边脸实测。」'
      },
      whyPlain: '前 3 秒决定观众要不要停下来；说清「对谁有用 + 有什么问题 + 能看到什么结果」，后面的证明才有机会被看到。',
      whyPro: '钩子强度 1→3：人群+痛点+结果前置，提升首帧信息密度与曝光承接；但钩子类型只影响曝光分布，不能替代证明与 CTA。',
      expectedGain: { low: 2, high: 6, unit: '分', dimension: 'D-D', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 31, reason: '31 号开头直接给「30 秒成膜」效果承诺，是效果前置的正面样例' },
      effort: '小', tags: ['hook', 'opening'], dedupeKey: 'hook-weak',
      glossIds: ['hook_strength', 'stage_s1', 'factor_hook']
    },
    {
      id: 'S1-02', stage: 'S1', category: '钩子', dimensionId: 'D-B', basePriority: 'P1',
      title: '开头没点名「谁该看」',
      trigger: { kind: 'all', of: [
        { kind: 'feature', feature: 'audience_callout', op: '==', value: 0 },
        { kind: 'feature', feature: 'pain_point', op: '<=', value: 1 }
      ] },
      issuePlain: '全程没有点到具体人群（黄黑皮/油皮/干皮/手残党/30+），痛点也说得比较泛（「卡粉」「不服帖」）。观众会觉得「这条不是说我」。',
      issuePro: '专业依据：audience_callout=0 且 pain_point≤1（0 无 / 1 泛泛 / 2 具象场景）；精准人群是引流效率 D-B 的核心抓手。',
      evidenceHint: '检查开场口播与字幕里是否有明确人群词 + 具象场景。',
      howTo: {
        window: '0–5 秒',
        visual: '字幕打出人群关键词（如「油皮/黄黑皮/手残党」），画面配对应肤质状态。',
        script: '「油皮姐妹注意：下午 T 区出油、底妆斑驳的，这条按你的肤质讲。」'
      },
      rewrite: {
        before: '「这款粉底液遮瑕很好，大家都可以用。」',
        after: '「油皮、黄黑皮姐妹注意：下午 T 区出油斑驳的，这条按你的肤质讲怎么选。」'
      },
      whyPlain: '观众刷到视频时只在想「这跟我有关吗」；点名人群就是回答这个问题。',
      whyPro: '人群点名 + 具象痛点可提升内容与目标人群匹配度，进而改善 I3 曝光进房效率；不承诺必然提升份额。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-B', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号开场直接点名「黄黑皮/自然白/白皮」并给色号，是人群+适配的正面样例' },
      effort: '小', tags: ['hook', 'audience'], dedupeKey: 'hook-audience',
      glossIds: ['stage_s1', 'i3_entry']
    },
    {
      id: 'S1-03', stage: 'S1', category: '钩子', dimensionId: 'D-B', basePriority: 'P1',
      title: '钩子占太久，挤掉了产品证明',
      trigger: { kind: 'feature', feature: 'hook_share', op: '>', value: 0.35 },
      issuePlain: '开场铺垫太长（超过全片 35% 还没进入产品），观众可能划走，也压缩了后面讲证据的时间。',
      issuePro: '专业依据：钩子占比健康线 5%–15%（本模型 band：2%–15% 满分，>35% 扣分）；结构效率维度按「阶段占比合理性」评估。',
      evidenceHint: '看时间轴 S1 结束时间占总时长的比例。',
      howTo: {
        window: '0–3 秒（最长不超过全片 15%）',
        visual: '把铺垫压成 1 个镜头，直接切结果画面。',
        script: '「黄黑皮别再瞎买粉底了——先看结果（切对比画面），再告诉你为什么。」'
      },
      rewrite: {
        before: '「大家好，我是做美妆很多年的……今天想跟大家聊聊底妆选择的问题……（30 秒铺垫）」',
        after: '「黄黑皮别再瞎买粉底了——先看这半边脸的结果，再告诉你为什么。」'
      },
      whyPlain: '前 3 秒抓人之后，观众想马上看到「东西到底行不行」，铺垫太久会流失。',
      whyPro: '压缩 S1 到健康区间，把时长让给 S2 证明与 S4 进房，改善结构效率与 D-B 效率。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-B', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号 6 秒左右就进入赠品/产品信息，节奏紧凑' },
      effort: '小', tags: ['hook', 'pace'], dedupeKey: 'hook-too-long',
      glossIds: ['hook_share', 'stage_s1', 'stage_completeness']
    },
    {
      id: 'S1-04', stage: 'S1', category: '钩子', dimensionId: 'D-D', basePriority: 'P2',
      title: '首帧没有产品也没有人脸',
      trigger: { kind: 'all', of: [
        { kind: 'feature', feature: 'first3s_face', op: '==', value: 0 },
        { kind: 'feature', feature: 'first3s_product', op: '==', value: 0 }
      ] },
      issuePlain: '前 3 秒画面里既没有真人也没有产品，观众不知道这条视频在讲什么。',
      issuePro: '专业依据：first3s_face / first3s_product = 0；首帧信息密度低会拉低曝光承接（D-D），但对导流链路影响有限，属加分项。',
      evidenceHint: '抽首帧看画面主体。',
      howTo: {
        window: '0–1 秒',
        visual: '首帧给「人脸 + 产品」同框（手持产品对镜头/上妆半边脸）。',
        script: '「就它，把我这半边脸的暗沉盖住了。」'
      },
      rewrite: {
        before: '（空镜/标题卡 3 秒）',
        after: '（首帧：手持产品 + 半边脸上妆对比，大字「8 小时不暗沉」）'
      },
      whyPlain: '刷视频时第一眼决定要不要停留；人和产品同框最直观。',
      whyPro: '提升前 3 秒视觉信息密度与产品可见度（F4 画面力），改善曝光承接；对导流链路不是决定性项。',
      expectedGain: { low: 1, high: 4, unit: '分', dimension: 'D-D', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号首帧就是产品特写+大字，产品可见度直接拉满（该样本 D-D 64 分）' },
      effort: '小', tags: ['hook', 'visual'], dedupeKey: 'hook-firstframe',
      glossIds: ['stage_s1', 'product_visibility', 'factor_visual']
    },
    {
      id: 'S1-05', stage: 'S1', category: '钩子', dimensionId: 'D-A', basePriority: 'P1',
      title: '开头就喊优惠，但产品还没证明',
      trigger: { kind: 'all', of: [
        { kind: 'feature', feature: 'hook_type', op: 'in', value: ['优惠稀缺前置'] },
        { kind: 'feature', feature: 'proof_strength', op: '<=', value: 1 }
      ] },
      issuePlain: '前 3 秒先把价格/赠品喊出来，但后面没有产品证明——容易吸来只图便宜的人，进房后承接差。',
      issuePro: '专业依据：钩子类型「优惠稀缺前置」+ 证明力≤1，是 K1 类典型风险组合；福利主导但证据不足会降低进房后质量（D-C）。',
      evidenceHint: '核对开头 3 秒与中段：福利占比 vs 产品证据占比。',
      howTo: {
        window: '0–3 秒 + S2 中段',
        visual: '优惠信息先压成 1 个贴片，把画面让给上脸/对比证据。',
        script: '「先看效果——好用我再告诉你今天拍一发六送什么。」'
      },
      rewrite: {
        before: '「89！89 不是一瓶也不是两瓶，老板大放假！」（后续无产品证明）',
        after: '「先看这半边脸——8 小时不暗沉。确认好用，我再告诉你今天拍一发六送什么。」'
      },
      whyPlain: '只靠便宜吸引来的人，进直播间后不一定会买，还会拉低承接与转化。',
      whyPro: '先证明再让利（proof before benefit）可改善进房人群质量，影响 D-C 承接与 D-B 效率；机制与证明的先后顺序是内容结构问题，非投放问题。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-A', confidence: '低-中' },
      applies: { archetypes: ['K1', 'K2', 'K5'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号也是优惠前置，但中段补了遮瑕力/持妆/色号等产品信息，结构更平衡' },
      effort: '中', tags: ['hook', 'benefit'], dedupeKey: 'benefit-led',
      glossIds: ['benefit_led', 'proof_strength', 'k1']
    },
    {
      id: 'S1-06', stage: 'S1', category: '钩子', dimensionId: 'D-B', basePriority: 'P1',
      title: '产品出现太晚',
      trigger: { kind: 'feature', feature: 'first_product_time_s', op: '>', value: 8 },
      issuePlain: '口播过了 8 秒还没出现产品/品牌，观众可能还不确定你在卖什么就划走了。',
      issuePro: '专业依据：first_product_time_s > 8s；产品信息前置有利于内容与目标人群匹配，但也要给钩子留 3 秒空间。',
      evidenceHint: '看口播时间轴里第一次出现产品名/品牌的时间点。',
      howTo: {
        window: '3–8 秒',
        visual: '第 3 秒切产品特写，口播同步点名产品与核心卖点。',
        script: '「就是这瓶（举起产品）——主打 24 小时持妆不暗沉。」'
      },
      rewrite: {
        before: '「今天想跟大家聊一个很多姐妹都关心的话题……（10 秒后才出现产品）」',
        after: '「黄黑皮卡粉的看这瓶——（第 3 秒举起产品）主打 24 小时持妆不暗沉。」'
      },
      whyPlain: '越早让观众知道「在讲什么产品」，越容易留住真正想买的人。',
      whyPro: '产品首次出现时间前置，提升信息匹配与曝光进房效率；注意与钩子强度平衡，不要牺牲前 3 秒的抓人效果。',
      expectedGain: { low: 2, high: 6, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 31, reason: '31 号 4 秒左右就出现产品与核心卖点' },
      effort: '小', tags: ['hook', 'product'], dedupeKey: 'product-late',
      glossIds: ['stage_s1', 'stage_s2', 'i3_entry']
    },
    /* --------------------------------------------------- S2 产品介绍 */
    {
      id: 'S2-01', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P0',
      title: '产品只有「好用」，没有可验证证据',
      trigger: { kind: 'feature', feature: 'proof_strength', op: '<=', value: 1 },
      issuePlain: '通篇是「好用/绝了/真的推荐」这类形容词，没有演示、对比、成分或具体数字——观众只能选择信或不信。',
      issuePro: '专业依据：证明强度 0–1（0 无 / 1 单一弱证明）；证明力是导流效率 D-B 的关键内容杠杆，演示+对比+具体参数三类叠加最强（3 分）。',
      evidenceHint: '找 S2 里有没有一个「亲眼看到」的时刻：上脸、对比、测试、成分表、具体参数。',
      howTo: {
        window: 'S2 中段 5–8 秒',
        visual: '给一次真实演示：上脸半边对比 / 纸巾刮蹭 / 喷水测试 / 8 小时实拍。',
        script: '「现在看这里（指脸）：这边是上过的，这边没上——同一光线，你自己看暗沉差别。」'
      },
      rewrite: {
        before: '「这款粉底真的很好用，我强烈推荐大家试试。」',
        after: '「现在看这里：这边上过、这边没上，同一光线——暗沉和毛孔的差别你自己看。」'
      },
      whyPlain: '观众不信形容词，只信自己看到的；给一个「亲眼看到」的时刻，比多说十个「好用」有用。',
      whyPro: '证明强度 1→2/3：增加演示/对比/具体数字证据，提升 I3 曝光进房效率的内容抓手；注意不得编造数据，参数需可核对。',
      expectedGain: { low: 5, high: 12, unit: '分', dimension: 'D-B', confidence: '中低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号有上妆过程+前后对比+具体参数，证明力 100 分' },
      effort: '中', tags: ['proof'], dedupeKey: 'proof-weak',
      glossIds: ['proof_strength', 'factor_proof', 'stage_s2']
    },
    {
      id: 'S2-02', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P0',
      title: '缺一个「亲眼看到」的演示时刻',
      trigger: { kind: 'feature', feature: 'has_demo_proof', op: '==', value: 0 },
      issuePlain: '视频里只有口播和产品图，没有上脸/试色/持妆测试的演示画面，观众对效果只能想象。',
      issuePro: '专业依据：has_demo_proof=0（文本/画面均无演示）；证明时刻（上脸/刮蹭/前后对比）是画面侧最强的信任证据。',
      evidenceHint: '检查关键帧里有没有「正在用」的画面，而不是只有产品摆拍。',
      howTo: {
        window: 'S2 中段 5–8 秒',
        visual: '加一段 2–3 秒的上妆/试色/持妆测试实拍，产品与脸同框。',
        script: '「我现在直接上脸给你们看——先上半边，等 8 小时再看这边。」'
      },
      rewrite: {
        before: '（纯产品图 + 口播「遮瑕很好」）',
        after: '（实拍：挤一泵上脸拍开 → 8 小时后同角度对比）「左边刚上、右边 8 小时，你自己看。」'
      },
      whyPlain: '「正在用」的画面比「产品摆在那里」更让人相信效果。',
      whyPro: '补充 demo_presence/demo_type 证据，提升证明力 F2 与 D-B 效率；实测演示也是复核时最易核对的证据类型。',
      expectedGain: { low: 5, high: 12, unit: '分', dimension: 'D-B', confidence: '中低' },
      applies: { archetypes: ['K1', 'K2', 'K3', 'K5'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号完整演示上妆过程与对比，是演示型正面样例' },
      effort: '中', tags: ['proof', 'demo'], dedupeKey: 'no-demo',
      glossIds: ['demo_proof', 'proof_strength', 'stage_s2']
    },
    {
      id: 'S2-03', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P1',
      title: '缺对比：没有「前后/左右/同类」参照',
      trigger: { kind: 'feature', feature: 'has_comparison', op: '==', value: 0 },
      issuePlain: '只讲「用完好看」，没有前后对比、左右脸对比或与同类产品的参照，观众很难感知差别。',
      issuePro: '专业依据：has_comparison=0；对比是证明力的三类核心证据之一（演示 + 对比 + 具体数字）。',
      evidenceHint: '看画面有没有「同一条件下两个状态」的同框对比。',
      howTo: {
        window: 'S2 中段 3–5 秒',
        visual: '半边脸上妆、半边脸素颜，同一光线同一角度同框；或前后同一角度对比图。',
        script: '「同一光线：这边没上、这边上了——暗沉和毛孔差别就在这。」'
      },
      rewrite: {
        before: '「上完真的很服帖，妆感很高级。」',
        after: '「同一光线，左边素颜、右边上完——你自己看毛孔和暗沉的差别。」'
      },
      whyPlain: '「对比」是最快让人看懂差别的办法，比形容一百句都直观。',
      whyPro: '补 has_comparison 证据，提升 F2 证明力；对比必须同条件、可核对，不能拼接伪造。',
      expectedGain: { low: 4, high: 10, unit: '分', dimension: 'D-B', confidence: '中低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号有半边脸/前后对比素材（虽以机制为主，对比可用）' },
      effort: '小', tags: ['proof', 'comparison'], dedupeKey: 'no-comparison',
      glossIds: ['proof_strength', 'factor_proof', 'v_text_consistency']
    },
    {
      id: 'S2-04', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P1',
      title: '缺具体数字/参数',
      trigger: { kind: 'feature', feature: 'has_specific_number', op: '==', value: 0 },
      issuePlain: '只说「持妆很久/遮瑕很好」，没给具体数字（几小时、几秒、几成、多少毫升），可信度和记忆点都弱。',
      issuePro: '专业依据：has_specific_number=0；具体数字是证明力中可核对、可复述的强证据（如 30 秒成膜、持妆 8 小时）。',
      evidenceHint: '看口播/字幕里有没有可核对的具体参数。',
      howTo: {
        window: 'S2 中段',
        visual: '把关键数字做成大字幕/贴片（如「30s 成膜」「持妆 8h」）。',
        script: '「30 秒成膜，8 小时持妆——这两个数字你们可以自己计时验证。」'
      },
      rewrite: {
        before: '「成膜很快，持妆也特别久。」',
        after: '「30 秒成膜、8 小时持妆——你可以自己计时验证。」'
      },
      whyPlain: '具体数字让人能记住、能核对，比形容词可信。',
      whyPro: '补 has_specific_number 证据，提升 F2 与信息密度；数字必须真实可核对，不能与实物矛盾。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-B', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 31, reason: '31 号「30 秒成膜」把数字做成了记忆点' },
      effort: '小', tags: ['proof', 'number'], dedupeKey: 'no-number',
      glossIds: ['proof_strength', 'factor_proof']
    },
    {
      id: 'S2-05', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P1',
      title: '缺色号/肤质适配：观众不知道「我该选哪个」',
      trigger: { kind: 'feature', feature: 'shade_or_fit', op: '==', value: 0 },
      issuePlain: '没有告诉观众「黄一白选哪个、油皮选哪个、谁不适合」，想买的人还要自己去猜、去问。',
      issuePro: '专业依据：shade_or_fit=0；色号/肤质适配是引流效率 D-B 的精准匹配信号，也影响进房后的选品效率。',
      evidenceHint: '看 S2 有没有「按肤质/肤色对号入座」的表述。',
      howTo: {
        window: 'S2 后段 3–5 秒',
        visual: '并列展示 2–3 个色号的手臂试色，字幕标「黄一白→01」等。',
        script: '「黄一白选 01、自然白选 02；油皮选持妆版，干皮选滋润版——按肤质对号入座。」'
      },
      rewrite: {
        before: '「色号很多，总有一个适合你。」',
        after: '「黄一白选 01、自然白选 02；油皮选持妆版、干皮选滋润版——按你的肤质对号入座。」'
      },
      whyPlain: '告诉观众「你该选哪个」，他才不用去别处找答案，也更愿意进直播间问。',
      whyPro: '补 shade_or_fit 证据，提升内容与目标人群匹配度（I3）；同时点一句「谁不适合」能减少错买。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-B', confidence: '低-中' },
      applies: { archetypes: ['K1', 'K2', 'K5', 'K3'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号按肤色给色号建议，是适配信息的正面样例' },
      effort: '小', tags: ['proof', 'fit'], dedupeKey: 'no-shade',
      glossIds: ['shade_fit', 'i3_entry', 'stage_s2']
    },
    {
      id: 'S2-06', stage: 'S2', category: '产品介绍', dimensionId: 'D-A', basePriority: 'P0',
      title: '福利讲太多，产品证明太少（顺序反了）',
      trigger: { kind: 'feature', feature: 'benefit_led_weak_product', op: '==', value: 1 },
      issuePlain: '赠品/价格/限时讲了一大段，但产品好在哪没讲透——观众会因为「便宜」进来，却不一定留得住。',
      issuePro: '专业依据：benefit_led_weak_product=1（证明力≤1 且机制≥2）；这是 K1 类核心风险标记，会拉低进房人群质量与 D-C 承接。',
      evidenceHint: '统计 S2 与 S3 的时长占比：福利段是不是挤掉了产品段。',
      howTo: {
        window: 'S2 前 5–8 秒（福利段压到 1/3）',
        visual: '先把画面给上脸/对比证据，价格贴片退到角标或后置。',
        script: '「先看效果——确认好用，我再告诉你今天拍一发六送什么。」'
      },
      rewrite: {
        before: '「下单一瓶送六件，买一次够用一整年！」（重复 20 秒）',
        after: '「先看上脸效果（演示 5 秒）——确认好用，我再告诉你：今天拍一发六，送替换装和粉扑。」'
      },
      whyPlain: '先让观众信「东西好」，再告诉他「现在买划算」，顺序对了人才留得住。',
      whyPro: '把福利段压缩到约 1/3、前置产品证据，可降低低质人群占比、改善 D-C 承接；机制本身不是问题，顺序与配比才是。',
      expectedGain: { low: 4, high: 10, unit: '分', dimension: 'D-A', confidence: '低-中' },
      applies: { archetypes: ['K1', 'K2', 'K5'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号虽然也是机制型，但产品段有遮瑕力/持妆/色号信息，结构更平衡' },
      effort: '中', tags: ['benefit', 'structure'], dedupeKey: 'benefit-led',
      glossIds: ['benefit_led', 'mechanism_strength', 'proof_strength']
    },
    {
      id: 'S2-07', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P1',
      title: '产品介绍只占一小段，没讲透（<20%）',
      trigger: { kind: 'feature', feature: 'intro_share', op: '<', value: 0.2 },
      issuePlain: '产品介绍时长占比不到 20%：观众刚知道你卖什么，就切到福利/结尾了。',
      issuePro: '专业依据：intro_share<20% 扣分（健康 35%–70%）；结构效率与证明力都依赖足够的 S2 篇幅。',
      evidenceHint: '看时间轴：S2 时长 / 总时长。',
      howTo: {
        window: 'S2 扩到全片 35%–50%',
        visual: '把产品演示/对比补到 5–8 秒，别用一张产品图带过。',
        script: '「具体为什么好用，我拆三点：质地、遮瑕、持妆——每点给你看证据。」'
      },
      rewrite: {
        before: '「这款不错，今天有活动，快去买。」',
        after: '「拆三点：质地（上手推开）、遮瑕（半边对比）、持妆（8 小时实拍）——每点都给你看证据。」'
      },
      whyPlain: '产品没讲透，观众没有「值得买」的判断依据，只能靠价格决定。',
      whyPro: '提高 S2 占比到健康区间，改善结构完整度与 D-B 效率；注意别把时长加在重复卖点上，要加证据。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-B', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号产品段约 29 秒/54 秒，占了足够篇幅讲透' },
      effort: '中', tags: ['structure', 'product'], dedupeKey: 'intro-short',
      glossIds: ['stage_s2', 'stage_completeness', 'factor_structure']
    },
    {
      id: 'S2-08', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P1',
      title: '卖点堆太多，观众一个都没记住',
      trigger: { kind: 'feature', feature: 'info_focus', op: '==', value: 0 },
      issuePlain: '一条视频塞了七八个卖点（遮瑕、持妆、养肤、防水、防晒、控油……），反而记不住核心是什么。',
      issuePro: '专业依据：info_focus=0（堆砌多卖点）；单点打透（2 分）更利于记忆与转化，其余卖点一句话带过。',
      evidenceHint: '数一数视频里出现的卖点数量，以及每个卖点停留时长。',
      howTo: {
        window: 'S2 全段',
        visual: '主卖点配最长、最清楚的证据画面；其他卖点用 1 个镜头/字幕带过。',
        script: '「这条只讲一件事：8 小时不暗沉。其他参数放最后一句。」'
      },
      rewrite: {
        before: '「遮瑕、持妆、养肤、防水、防晒、控油、不卡粉、不暗沉……」',
        after: '「这条只讲一个点：8 小时不暗沉。（演示）其余参数最后一句带过：防水、养肤、控油都有。」'
      },
      whyPlain: '观众记不住八个卖点，但能记住一个；记住一个，才可能冲着它来直播间。',
      whyPro: '提高卖点聚焦度（info_focus 0→2），改善信息传达与转化效率；堆砌卖点也会稀释证明时长。',
      expectedGain: { low: 3, high: 7, unit: '分', dimension: 'D-B', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 31, reason: '31 号围绕「30 秒成膜奶油肌」单点打透，结构清晰' },
      effort: '小', tags: ['structure', 'focus'], dedupeKey: 'info-focus',
      glossIds: ['info_focus', 'factor_structure']
    },
    {
      id: 'S2-09', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P0',
      title: '口播说卖点，画面没跟上（声画不同步）',
      trigger: { kind: 'feature', feature: 'v_text_consistency', op: '<=', value: 1 },
      issuePlain: '口播讲「很持妆」，画面还在拍包装；口播讲「遮瑕」，画面却是空镜——观众「听到了但没看到」。',
      issuePro: '专业依据：v_text_consistency≤1（0 画不对题 / 1 弱相关）；要求口播卖点 0.5 秒内出现对应画面证据。',
      evidenceHint: '逐句对照口播与画面：讲到哪个卖点，画面是不是对应证据。',
      howTo: {
        window: 'S2 全段逐句对齐',
        visual: '成分→特写、持妆→实测、福利→贴片、色号→试色，做到「说啥看啥」。',
        script: '「我说到哪，你就看到哪——现在说持妆，画面就是 8 小时后实拍。」'
      },
      rewrite: {
        before: '「持妆特别好（画面：产品摆拍）……遮瑕也很强（画面：空镜）」',
        after: '「持妆特别好（画面：8 小时后实拍）……遮瑕很强（画面：半边脸对比）」'
      },
      whyPlain: '说到哪就让人看到哪，观众才会信；说和做对不上，信任直接打折。',
      whyPro: '补 v_text_consistency（≤1→≥2），改善结构力 F5 与进房效率；没有画面证据的卖点宁可删掉。',
      expectedGain: { low: 5, high: 10, unit: '分', dimension: 'D-B', confidence: '中低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号口播与画面对应较同步（v_text_consistency=3）' },
      effort: '中', tags: ['consistency', 'visual'], dedupeKey: 'av-sync',
      glossIds: ['v_text_consistency', 'factor_structure', 'trust']
    },
    {
      id: 'S2-10', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P1',
      title: '没有成分/技术解释，只有感受描述',
      trigger: { kind: 'feature', feature: 'has_ingredient_tech', op: '==', value: 0 },
      issuePlain: '只讲「肤感好/很服帖」，没有说清靠什么成分或技术做到，观众不知道它和别家有什么不同。',
      issuePro: '专业依据：has_ingredient_tech=0；成分/技术是证明力的三类证据之一，配合具体数字更有说服力；只能用客户提供的成分表，不得编造。',
      evidenceHint: '看口播/字幕有没有「成分名 + 解决什么问题 + 多久见效」的完整表述。',
      howTo: { window: 'S2 中段 3–5 秒', visual: '成分表/质地特写与口播同步，字幕打出成分名。', script: '「它靠的是（成分/技术）——解决的就是（问题），（时长）能感觉到。」' },
      rewrite: { before: '「质地很好推开，肤感很舒服。」', after: '「质地轻是因为（成分/技术），推开不搓泥——（时长）后你能感觉到服帖度差别。」' },
      whyPlain: '说清「靠什么起作用」，比只说感觉更像专业推荐。',
      whyPro: '补 has_ingredient_tech 证据，提升 F2 证明力；成分表必须来自客户提供的资料，写错属虚假宣传风险。',
      expectedGain: { low: 2, high: 6, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['K1', 'K2', 'K3', 'K5'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号讲了精华添加与粉体结构，成分信息与效果对应' },
      effort: '小', tags: ['proof', 'ingredient'], dedupeKey: 'no-ingredient',
      glossIds: ['proof_strength', 'factor_proof']
    },
    {
      id: 'S2-11', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P1',
      title: '没有自用/背书证据，信任缺一块',
      trigger: { kind: 'feature', feature: 'self_use_evidence', op: '==', value: 0 },
      issuePlain: '没有「我自己用了多久/身边人也在用/化妆师推荐」这类可信的信任状，观众会怀疑是纯广告。',
      issuePro: '专业依据：self_use_evidence=0；自用/回购/身边人/化妆师背书属于低成本、高可信的补强证据，但必须真实（不可虚构人设）。',
      evidenceHint: '看有没有使用时长、空瓶、身边人反馈、专业人士推荐等真实信息。',
      howTo: { window: 'S2 前段 2–3 秒', visual: '空瓶/使用痕迹/多支回购同框，别用网图。', script: '「这瓶我自用了（时长），空瓶在这——我妹和我妈现在都在用。」' },
      rewrite: { before: '「这款真的很好用，推荐给大家。」', after: '「这瓶我自用了小半年，空瓶都在这——我妹现在也跟着在用。」' },
      whyPlain: '真人真实使用痕迹，比单纯说「好用」更容易让人信。',
      whyPro: '补 self_use_evidence/has_experience_recommend 证据，提升信任与 F2；若为达人合作需按平台规则标注，不得虚构使用经历。',
      expectedGain: { low: 2, high: 6, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['K5', 'K1', 'K2'], intents: ['*'] },
      reference: { fid: 53, reason: '53 号是真人种草型，自用时长/家人使用等信任状较充分（虽证据可再具体）' },
      effort: '小', tags: ['proof', 'trust'], dedupeKey: 'no-selfuse',
      glossIds: ['proof_strength', 'k5']
    },
    {
      id: 'S2-12', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P1',
      title: '画面里没有「演示类型」的有效展示',
      trigger: { kind: 'feature', feature: 'demo_type', op: 'in', value: ['无演示'] },
      issuePlain: '画面停留在产品摆拍/口播，没有上妆、试色、持妆或质地展示，观众看不到过程。',
      issuePro: '专业依据：demo_type=无演示；画面侧演示（上妆过程/试色对比/持妆测试/质地展示）是证明时刻的核心载体。',
      evidenceHint: '看关键帧里有没有「正在操作产品」的过程画面。',
      howTo: { window: 'S2 中段 3–5 秒', visual: '补一个 2–3 秒的操作过程：挤一泵/拍开/试色/喷水测试。', script: '「我现在直接上手——挤一泵、拍开，你看这个质地。」' },
      rewrite: { before: '（产品摆拍 + 口播）', after: '（特写：挤一泵 → 手背推开 → 半脸拍开，全程字幕说明）' },
      whyPlain: '「过程」比「结果图」更让人觉得真实。',
      whyPro: '补 demo_presence/demo_type，提升画面侧证明力 F2；演示画面要与口播卖点同步（v_text_consistency）。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-B', confidence: '低-中' },
      applies: { archetypes: ['K1', 'K2', 'K5'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号有完整上妆过程演示' },
      effort: '中', tags: ['proof', 'demo'], dedupeKey: 'no-demo',
      glossIds: ['demo_proof', 'product_visibility']
    },
    /* ------------------------------------------------------- S3 机制 */
    {
      id: 'S3-01', stage: 'S3', category: 'CTA机制', dimensionId: 'D-A', basePriority: 'P0',
      title: '完全没有「现在买」的理由',
      trigger: { kind: 'feature', feature: 'mechanism_strength', op: '==', value: 0 },
      issuePlain: '视频讲完产品就结束了，没有赠品、价格、限时或保障——观众觉得好，也没有马上行动的理由。',
      issuePro: '专业依据：机制强度=0（无明确购买推动）；S3 缺失会让导流链路只剩「种草」，直接拉低 D-A 份额。',
      evidenceHint: '看 S3 段落有没有任何购买推动信息。',
      howTo: { window: 'S3 段 5–8 秒', visual: '价格/赠品/时间做成 2–3 个贴片，与口播同步出现。', script: '「今天直播间拍一发六，正装+替换装+粉扑；只到今晚 24 点。」' },
      rewrite: { before: '「喜欢的话可以去看看。」', after: '「今天直播间拍一发六，还送粉扑；这个机制只到今晚 24 点。」' },
      whyPlain: '观众需要一句「为什么现在买」，否则再好也会先收藏、然后忘掉。',
      whyPro: '补机制强度 0→2/3，改善 S3 完整度与 D-A；机制必须与直播间真实活动一致。',
      expectedGain: { low: 5, high: 12, unit: '分', dimension: 'D-A', confidence: '中低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号机制段完整（赠品/价格/紧迫齐备），可作结构参考' },
      effort: '小', tags: ['mechanism'], dedupeKey: 'mechanism-none',
      glossIds: ['mechanism_strength', 'stage_s3']
    },
    {
      id: 'S3-02', stage: 'S3', category: 'CTA机制', dimensionId: 'D-A', basePriority: 'P1',
      title: '只有一类购买理由，行动力不够',
      trigger: { kind: 'feature', feature: 'mechanism_strength', op: '==', value: 1 },
      issuePlain: '只说了「有赠品」或只说了「今天便宜」，理由单薄，观众容易再等等。',
      issuePro: '专业依据：机制强度=1（单一机制）；双机制/多机制叠加 + 真实紧迫感（3 分）才更有行动力。',
      evidenceHint: '数一数购买理由类型：赠品/价格/限时/保障/折算。',
      howTo: { window: 'S3 中段 5–8 秒', visual: '把第二类理由做成独立贴片，与口播同步。', script: '「除了拍一发六，30ml 折算一件不到 30；先拿试用装试色，不满意可退。」' },
      rewrite: { before: '「今天买送小样。」', after: '「今天拍一发六；30ml 折算一件不到 30；先用试用装试色，不满意可退。」' },
      whyPlain: '多一个理由，少一分犹豫。',
      whyPro: '机制强度 1→2/3，改善 S3 完整度；不得虚构价格/赠品，保障规则需真实。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-A', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号同时给了买赠、价格与保障，机制组合完整' },
      effort: '小', tags: ['mechanism'], dedupeKey: 'mechanism-weak',
      glossIds: ['mechanism_strength', 'stage_s3']
    },
    {
      id: 'S3-03', stage: 'S3', category: 'CTA机制', dimensionId: 'D-A', basePriority: 'P1',
      title: '没有价格锚点，「便宜」感觉不到',
      trigger: { kind: 'feature', feature: 'has_price_anchor', op: '==', value: 0 },
      issuePlain: '没有「平时多少、今天多少」的对比，观众不知道现在买到底划算在哪。',
      issuePro: '专业依据：has_price_anchor=0；价格锚点是机制力 F3 的组成（权重 0.2），与直播间实际价必须一致。',
      evidenceHint: '看有没有具体价格与对比（原价/日常价/直播间价）。',
      howTo: { window: 'S3 前段 2–3 秒', visual: '价格对比贴片：原价划线 + 直播间价大字。', script: '「平时 149，今天直播间 119——只限这一场。」' },
      rewrite: { before: '「今天有优惠。」', after: '「平时 149、今天直播间 119，只限这一场。」' },
      whyPlain: '有对比才知道省了多少。',
      whyPro: '补 has_price_anchor，提升机制力；价格必须真实、与直播一致，否则违规。',
      expectedGain: { low: 2, high: 5, unit: '分', dimension: 'D-A', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号有明确价格与赠品价值信息' },
      effort: '小', tags: ['mechanism', 'price'], dedupeKey: 'no-price-anchor',
      glossIds: ['price_anchor', 'factor_mechanism']
    },
    {
      id: 'S3-04', stage: 'S3', category: 'CTA机制', dimensionId: 'D-C', basePriority: 'P1',
      title: '没有紧迫/稀缺信息',
      trigger: { kind: 'feature', feature: 'has_urgency', op: '==', value: 0 },
      issuePlain: '没有时间或数量限制，观众会觉得「什么时候买都行」，行动被推迟。',
      issuePro: '专业依据：has_urgency=0；紧迫感要与真实时间/库存对应，不能天天「最后一天」（会被观众免疫且可能违规）。',
      evidenceHint: '看有没有具体时间点/场次/库存信息。',
      howTo: { window: 'S3 后段 2–3 秒', visual: '倒计时/场次时间贴片。', script: '「这个价只在今晚 8 点这场，过点恢复原价。」' },
      rewrite: { before: '「喜欢的可以买。」', after: '「这个机制只在今晚 8 点这场，过点恢复原价。」' },
      whyPlain: '有截止时间，人才会现在就决定。',
      whyPro: '补 has_urgency，提升机制强度与 D-C；紧迫信息必须真实可核对。',
      expectedGain: { low: 2, high: 5, unit: '分', dimension: 'D-C', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号有紧迫/稀缺话术（倒计时类）' },
      effort: '小', tags: ['mechanism', 'urgency'], dedupeKey: 'no-urgency',
      glossIds: ['urgency', 'mechanism_strength']
    },
    {
      id: 'S3-05', stage: 'S3', category: 'CTA机制', dimensionId: 'D-C', basePriority: 'P1',
      title: '没有试用/退货保障，决策风险高',
      trigger: { kind: 'feature', feature: 'has_trial_guarantee', op: '==', value: 0 },
      issuePlain: '底妆怕买错色号/怕闷痘，没给「先试/可退」的保障，很多人会犹豫。',
      issuePro: '专业依据：has_trial_guarantee=0；降低决策风险的保障类机制能改善进房后承接（D-C），但要写清规则、不得承诺平台规则之外的退货。',
      evidenceHint: '看有没有试用装/先试色/退货说明。',
      howTo: { window: 'S3 中段 2–3 秒', visual: '试用装/退货规则字幕贴片。', script: '「先拿试用装试色，不合适按规则退，别直接拆正装。」' },
      rewrite: { before: '「放心买就行。」', after: '「先拿试用装试色，不合适按规则退——先别拆正装。」' },
      whyPlain: '告诉观众「买错也没关系」，他才敢下单。',
      whyPro: '补 has_trial_guarantee，缓解决策风险与承接流失；规则必须真实，避免绝对化承诺。',
      expectedGain: { low: 2, high: 5, unit: '分', dimension: 'D-C', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号有「好用再留、不好用直接退」的保障话术' },
      effort: '小', tags: ['mechanism', 'guarantee'], dedupeKey: 'no-guarantee',
      glossIds: ['trial_guarantee', 'mechanism_strength']
    },
    {
      id: 'S3-06', stage: 'S3', category: 'CTA机制', dimensionId: 'D-A', basePriority: 'P1',
      title: '利益机制型却没有赠品/套装',
      trigger: { kind: 'feature', feature: 'has_gift_bundle', op: '==', value: 0 },
      issuePlain: '作为机制型内容，只讲价格或只讲效果，没有「拍一发多/送替换装」这类可感知的赠品，机制感会弱。',
      issuePro: '专业依据：has_gift_bundle=0；K1/K2 的内容里赠品/套装是最直观的机制载体（机制力 F3 权重 0.2），赠品必须真实可发。',
      evidenceHint: '看有没有写清件数的赠品/套装信息。',
      howTo: { window: 'S3 前段 2–4 秒', visual: '把赠品摆件同框拍清楚，字幕标件数。', script: '「拍一发六：正装+替换装+粉扑+小样，件数都在这。」' },
      rewrite: { before: '「今天买很划算。」', after: '「拍一发六：正装+替换装+粉扑+小样，全在这（展示）。」' },
      whyPlain: '看得见的赠品，比「划算」两个字有感觉。',
      whyPro: '补 has_gift_bundle，提升机制力；避免「送很多」这类模糊表述，写清件数/价值。',
      expectedGain: { low: 2, high: 6, unit: '分', dimension: 'D-A', confidence: '低' },
      applies: { archetypes: ['K1', 'K2'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号赠品件数写得很清楚（拍一发多+多件赠品）' },
      effort: '小', tags: ['mechanism', 'gift'], dedupeKey: 'no-gift',
      glossIds: ['gift_bundle', 'factor_mechanism']
    },
    {
      id: 'S3-07', stage: 'S3', category: 'CTA机制', dimensionId: 'D-B', basePriority: 'P2',
      title: '机制+引导占太久，产品被挤压',
      trigger: { kind: 'feature', feature: 'cta_share', op: '>', value: 0.45 },
      issuePlain: '机制和进房引导加起来超过全片 45%，产品介绍被压缩，观众还没被说服就先听了一堆福利。',
      issuePro: '专业依据：S3+S4 健康占比 20%–45%；超过后产品段（35%–70%）被挤占，结构效率下降。',
      evidenceHint: '看时间轴：S3+S4 时长占总时长比例。',
      howTo: { window: 'S3/S4 各压缩 3–5 秒', visual: '把重复的福利话术合并成 1–2 个贴片。', script: '「机制就一句：拍一发六；重点还是先看产品（切回证明）。」' },
      rewrite: { before: '（重复讲 30 秒福利）', after: '（2 句讲完机制）→ 回到产品演示 → 结尾再补进房指令' },
      whyPlain: '福利讲太久，观众反而不知道产品好在哪。',
      whyPro: '把 S3+S4 占比压回健康区间，改善结构完整度与 D-B；机制信息可后置但不能缺失。',
      expectedGain: { low: 2, high: 5, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号产品段与机制段占比相对均衡' },
      effort: '小', tags: ['structure'], dedupeKey: 'cta-too-long',
      glossIds: ['stage_s3', 'stage_s4', 'stage_completeness']
    },
    /* ----------------------------------------------------- S4 进房引导 */
    {
      id: 'S4-01', stage: 'S4', category: '引导话术', dimensionId: 'D-A', basePriority: 'P0',
      title: '结尾没有「进直播间」指令',
      trigger: { kind: 'feature', feature: 'cta_live_instruction', op: '==', value: 0 },
      issuePlain: '全片没有让观众进直播间的动作指令，最多只说「喜欢可以看看」——导流链路在这里断了。',
      issuePro: '专业依据：cta_live_instruction=0；意图判定会落到 C/B1/B2，导流份额 D-A 缺乏直接抓手。官方口径「引流直播间次数」也吃这个动作。',
      evidenceHint: '听最后 3–5 秒：有没有「进直播间/来直播间/点左下角」这类明确动作。',
      howTo: { window: '结尾 3–5 秒', visual: '左下角箭头/直播间贴片 + 时间字幕。', script: '「现在点左下角进直播间，报视频再送小样，今晚 8 点等你。」' },
      rewrite: { before: '「喜欢的话可以去看看。」', after: '「现在点左下角进直播间，报视频再送小样，今晚 8 点等你。」' },
      whyPlain: '观众不会猜你想让他去哪，必须直接说。',
      whyPro: '补 cta_live_instruction=1，意图从 C/B→A，直接改善 S4 完整度与 D-A；指令要在最后 3–5 秒清晰出现。',
      expectedGain: { low: 5, high: 12, unit: '分', dimension: 'D-A', confidence: '中低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 31, reason: '31 号结尾有明确进直播间指令' },
      effort: '小', tags: ['cta'], dedupeKey: 'no-live-instruction',
      glossIds: ['cta_strength', 'intent', 'stage_s4']
    },
    {
      id: 'S4-02', stage: 'S4', category: '引导话术', dimensionId: 'D-A', basePriority: 'P0',
      title: '引导强度太弱，只有暗示没有指令',
      trigger: { kind: 'all', of: [
        { kind: 'feature', feature: 'cta_strength', op: '<=', value: 1 },
        { kind: 'feature', feature: 'cta_live_instruction', op: '==', value: 1 }
      ] },
      issuePlain: '结尾只说「有兴趣可以了解下」这类弱引导，没有明确动作 + 时间 + 专属福利，观众不知道下一步做什么。',
      issuePro: '专业依据：cta_strength≤1（0 无 / 1 暗示）；3 分=进房指令+时间/紧迫/专属福利三件套。',
      evidenceHint: '对照三件套：进房指令、时间、专属福利，齐了几句。',
      howTo: { window: '结尾 3–5 秒', visual: '三件套做成一行字幕：时间+进房+专属。', script: '「今晚 8 点开播，点进直播间报视频，多送一份试用装。」' },
      rewrite: { before: '「有兴趣的姐妹可以了解一下。」', after: '「今晚 8 点开播，点进直播间报视频，多送一份试用装。」' },
      whyPlain: '说清楚「去哪、什么时候、去了有什么好处」，人才会行动。',
      whyPro: '补 cta_strength 1→3（指令+时间+专属），改善意图等级与 D-A；注意与直播实际福利一致。',
      expectedGain: { low: 4, high: 10, unit: '分', dimension: 'D-A', confidence: '中低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号结尾把「点头像进直播间+专属价+机会不常有」说全了' },
      effort: '小', tags: ['cta'], dedupeKey: 'cta-weak',
      glossIds: ['cta_strength', 'stage_s4']
    },
    {
      id: 'S4-03', stage: 'S4', category: '引导话术', dimensionId: 'D-A', basePriority: 'P0',
      title: '无导流意图：纯种草，没让人「去哪」',
      trigger: { kind: 'intent', in: ['C'] },
      issuePlain: '看完全片只有种草，没有进直播间、挂车或搜索的动作指令——内容再好也难变成直播流量。',
      issuePro: '专业依据：意图 C（无导流意图，cta_strength=0 且无视觉 CTA）；导流链路断裂是最大的单点漏损。',
      evidenceHint: '确认结尾 5 秒是否完全没有行动指令。',
      howTo: { window: '结尾 3–5 秒（必要时重录）', visual: '加直播间入口贴片/箭头/时间字幕。', script: '「想要同款和完整试色的，今晚 8 点进直播间，报视频多送小样。」' },
      rewrite: { before: '（全片只展示产品，结尾「就分享到这里」）', after: '「想要同款和完整试色，今晚 8 点进直播间，报视频多送小样。」' },
      whyPlain: '没有「去哪」的指令，观众看完就划走了。',
      whyPro: '补 CTA 三件套把意图从 C 提升到 A/B；这是规则可识别、可直接改的链路问题。',
      expectedGain: { low: 6, high: 14, unit: '分', dimension: 'D-A', confidence: '中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号虽有进房但可对照 31 号的完整结尾结构' },
      effort: '小', tags: ['cta', 'intent'], dedupeKey: 'intent-c',
      glossIds: ['intent_c', 'cta_strength', 'stage_s4']
    },
    {
      id: 'S4-04', stage: 'S4', category: '引导话术', dimensionId: 'D-A', basePriority: 'P1',
      title: '只挂了小黄车，没让观众进直播间',
      trigger: { kind: 'intent', in: ['B1'] },
      issuePlain: '结尾引导的是「点左下角小黄车/购物车」，有行动但没进直播间——直播间的专属机制/讲解没被用上。',
      issuePro: '专业依据：意图 B1（弱进房-挂车）；挂车与进房是两条路径，直播间场景下应优先把流量导进直播间（A）。',
      evidenceHint: '确认结尾动作是「购物车」还是「进直播间」。',
      howTo: { window: '结尾 3–5 秒', visual: '加直播间入口箭头，购物车贴片缩小。', script: '「先别急着拍——进直播间报视频，多送一份试用装，还能按你肤质选色号。」' },
      rewrite: { before: '「左下角小黄车直接拍。」', after: '「先别拍——进直播间报视频，多送一份试用装，还能按你肤质选色号。」' },
      whyPlain: '直播间有讲解和专属福利，先让人进来，成交机会更大。',
      whyPro: '把 B1 路径改成 A（进房），改善意图等级与 D-A；注意两条路径的优惠需一致，避免「视频价 vs 直播价」冲突。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-A', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号以进直播间为主路径，可作为改法参考' },
      effort: '小', tags: ['cta', 'intent'], dedupeKey: 'intent-b1',
      glossIds: ['intent_b1', 'stage_s4']
    },
    {
      id: 'S4-05', stage: 'S4', category: '引导话术', dimensionId: 'D-A', basePriority: 'P1',
      title: '引导搜索/橱窗，路径太长',
      trigger: { kind: 'intent', in: ['B2'] },
      issuePlain: '结尾让观众「去搜索/点主页/看橱窗」，中间要多走几步，流失会明显。',
      issuePro: '专业依据：意图 B2（弱进房-搜索橱窗）；搜索/橱窗路径比直播间长，转化链路多一跳。',
      evidenceHint: '确认结尾动作是不是「搜索/主页/橱窗」。',
      howTo: { window: '结尾 3–5 秒', visual: '把搜索词改成一个直播间入口贴片。', script: '「不用搜了——直接点进直播间，报视频多送小样，今晚 8 点。」' },
      rewrite: { before: '「去搜索XX旗舰店就能买。」', after: '「不用搜了——直接点进直播间，报视频多送小样，今晚 8 点。」' },
      whyPlain: '每多一步，就多一批人放弃。',
      whyPro: '缩短行动路径（B2→A），提升进房效率与 D-A；搜索引导可作为补充，不建议作为主 CTA。',
      expectedGain: { low: 3, high: 7, unit: '分', dimension: 'D-A', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 31, reason: '31 号直接进直播间，路径最短' },
      effort: '小', tags: ['cta', 'intent'], dedupeKey: 'intent-b2',
      glossIds: ['intent_b2', 'stage_s4']
    },
    {
      id: 'S4-06', stage: 'S4', category: '引导话术', dimensionId: 'D-C', basePriority: 'P1',
      title: '有进房指令，但没说「什么时候」',
      trigger: { kind: 'all', of: [
        { kind: 'feature', feature: 'cta_live_instruction', op: '==', value: 1 },
        { kind: 'feature', feature: 'cta_time_info', op: '==', value: 0 }
      ] },
      issuePlain: '让观众进直播间，但没说开播时间/场次，观众可能现在点进去是空的，反而流失。',
      issuePro: '专业依据：cta_live_instruction=1 且 cta_time_info=0；时间信息影响进房及时性与 D-C 承接。',
      evidenceHint: '看结尾有没有具体开播时间/场次信息。',
      howTo: { window: '结尾 3–5 秒', visual: '时间贴片（今晚 8 点）。', script: '「今晚 8 点开播，先进来预约，开播第一时间提醒你。」' },
      rewrite: { before: '「点进直播间看看。」', after: '「今晚 8 点开播，点进直播间先预约，开播提醒你。」' },
      whyPlain: '告诉观众什么时候来，他才会安排时间。',
      whyPro: '补 cta_time_info，提升进房及时性与承接（D-C）；时间必须真实，避免「随时都在播」的模糊表述。',
      expectedGain: { low: 2, high: 6, unit: '分', dimension: 'D-C', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['A', 'B', 'B1', 'B2'] },
      reference: { fid: 15, reason: '15 号有「点头像进直播间」但时间信息可再明确，可作对照' },
      effort: '小', tags: ['cta'], dedupeKey: 'no-time-info',
      glossIds: ['cta_strength', 'stage_s4', 'i5_retention']
    },
    {
      id: 'S4-07', stage: 'S4', category: '引导话术', dimensionId: 'D-A', basePriority: 'P2',
      title: '没给「直播间专属」的理由',
      trigger: { kind: 'all', of: [
        { kind: 'feature', feature: 'cta_live_instruction', op: '==', value: 1 },
        { kind: 'feature', feature: 'cta_exclusive', op: '==', value: 0 }
      ] },
      issuePlain: '让观众进直播间，但没说「进来有什么是视频里没有的」——专属价、专属赠品、一对一选色都能成为理由。',
      issuePro: '专业依据：cta_exclusive=0；直播间专属福利是进房指令之外的「理由」，影响进房意愿。',
      evidenceHint: '看有没有「只在直播间/报暗号多送」这类表述。',
      howTo: { window: '结尾 3–5 秒', visual: '专属福利贴片与口播同步。', script: '「这个到手价和赠品只在直播间有，视频里下单没有——别买错地方。」' },
      rewrite: { before: '「进直播间看看。」', after: '「这个到手价和赠品只在直播间有，视频里下单没有——别买错地方。」' },
      whyPlain: '给一个「必须进直播间」的理由，进房才有动力。',
      whyPro: '补 cta_exclusive，丰富进房理由；专属福利必须真实，避免虚假宣传。',
      expectedGain: { low: 2, high: 5, unit: '分', dimension: 'D-A', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['A', 'B', 'B1', 'B2'] },
      reference: { fid: 15, reason: '15 号有「点进直播间加 19.9 得专属」的专属理由' },
      effort: '小', tags: ['cta'], dedupeKey: 'no-exclusive',
      glossIds: ['cta_strength', 'stage_s4']
    },
    {
      id: 'S4-08', stage: 'S4', category: '引导话术', dimensionId: 'D-C', basePriority: 'P1',
      title: '进房指令来得太晚（快结束时才出现）',
      trigger: { kind: 'feature', feature: 'first_cta_ratio', op: '>', value: 0.85 },
      issuePlain: '第一次提直播间已经接近片尾，中途被划走的人完全没听到；说明导流动作没有前置。',
      issuePro: '专业依据：first_cta_time_s / duration_s > 0.85；建议开场 10 秒埋一次轻引导、结尾再给强指令。',
      evidenceHint: '看第一次出现进房/直播间信息的时间点。',
      howTo: { window: '10 秒左右 + 结尾各一次', visual: '10 秒处小角标「直播间有完整试色」。', script: '「完整试色和福利在直播间，先看完这条（10s）……」' },
      rewrite: { before: '（53 秒才第一次提直播间）', after: '（12 秒轻引导）「完整试色和福利在直播间」→（结尾）「现在点进直播间，报视频多送小样」' },
      whyPlain: '中途刷到的人也需要一个「待会儿去哪」的提示。',
      whyPro: '二段式 CTA 提升曝光进房效率（I3）与召回；注意不要打断内容节奏。',
      expectedGain: { low: 2, high: 6, unit: '分', dimension: 'D-C', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['A', 'B', 'B1', 'B2'] },
      reference: { fid: 47, reason: '47 号 13 秒左右就出现第一次进房引导' },
      effort: '小', tags: ['cta'], dedupeKey: 'cta-late',
      glossIds: ['cta_strength', 'stage_s4', 'i3_entry']
    },
    {
      id: 'S4-09', stage: 'S4', category: '引导话术', dimensionId: 'D-A', basePriority: 'P1',
      title: '画面没有进房视觉线索',
      trigger: { kind: 'all', of: [
        { kind: 'feature', feature: 'live_guide_visual', op: '==', value: 0 },
        { kind: 'feature', feature: 'visual_cta_strength', op: '<=', value: 1 }
      ] },
      issuePlain: '口播可能提了进直播间，但画面没有箭头、入口贴片或倒计时，观众找不到入口。',
      issuePro: '专业依据：live_guide_visual=0 且 visual_cta_strength≤1；视觉引导能显著降低「知道但找不到」的流失。',
      evidenceHint: '看尾帧有没有可点击的入口/箭头/时间贴片。',
      howTo: { window: '结尾 3–5 秒', visual: '左下角箭头 + 直播间入口贴片 + 时间字幕，停留 2 秒以上。', script: '「看左下角箭头——点这里进直播间。」' },
      rewrite: { before: '（口播提直播间，画面无提示）', after: '「看左下角箭头——点这里进直播间（贴片停留 2 秒）。」' },
      whyPlain: '嘴上说「点进去」，手上要给他看到「点哪」。',
      whyPro: '补 live_guide_visual 与 visual_cta_strength，改善进房效率；贴片不能遮挡产品关键画面。',
      expectedGain: { low: 2, high: 5, unit: '分', dimension: 'D-A', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['A', 'B', 'B1', 'B2'] },
      reference: { fid: 31, reason: '31 号画面有进房视觉引导' },
      effort: '小', tags: ['cta', 'visual'], dedupeKey: 'no-visual-cta',
      glossIds: ['cta_strength', 'stage_s4', 'factor_visual']
    },
    /* --------------------------------------------------------- VIS 画面 */
    {
      id: 'VIS-01', stage: 'VIS', category: '画面', dimensionId: 'D-B', basePriority: 'P2',
      title: '画面质感粗糙（暗/糊/杂）',
      trigger: { kind: 'feature', feature: 'visual_quality_score', op: '<=', value: 1 },
      issuePlain: '画面偏暗、模糊或背景杂乱，观众对产品和人都会打折扣，也容易被判「不精致」。',
      issuePro: '专业依据：visual_quality_score≤1（1 粗糙 / 2 一般 / 3 精致）；画面是信任门槛，不是导流核心。',
      evidenceHint: '抽几帧看亮度/清晰度/背景。',
      howTo: { window: '全片', visual: '正面柔光 + 干净背景，产品占画面 1/3；手机拍也要保证光源在正面。', script: '（画面问题优先靠补光与背景解决，不必重写台词）' },
      rewrite: { before: '（逆光/暗光/杂背景）', after: '（正面柔光 + 纯色背景 + 产品占画面 1/3）' },
      whyPlain: '画面干净，人才愿意相信这是认真做的内容。',
      whyPro: '改善视觉质量（F4 画面力），提升完播与信任；自动指标健康范围：亮度 0.35–0.75、清晰度≥0.3。',
      expectedGain: { low: 1, high: 4, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号棚拍纯色背景 + 产品特写，画面质感稳定（画面力 90）' },
      effort: '中', tags: ['visual'], dedupeKey: 'visual-quality',
      glossIds: ['visual_quality', 'factor_visual']
    },
    {
      id: 'VIS-02', stage: 'VIS', category: '画面', dimensionId: 'D-B', basePriority: 'P1',
      title: '没有字幕，信息漏一半',
      trigger: { kind: 'feature', feature: 'subtitle_presence', op: '==', value: 0 },
      issuePlain: '口播内容没有字幕，静音刷到的人完全不知道你在讲什么；关键卖点也很难被记住。',
      issuePro: '专业依据：subtitle_presence=0；字幕是信息承载的基础，K6 无口播类必须靠字幕承载全部信息。',
      evidenceHint: '看画面有没有口播字幕。',
      howTo: { window: '全片', visual: '全片加字幕，关键词放大高亮（人群词/效果数字/进房指令）。', script: '（字幕与口播逐句同步，不额外加话）' },
      rewrite: { before: '（无字幕）', after: '（全片字幕 + 关键词放大：8 小时、不暗沉、进直播间）' },
      whyPlain: '很多人是静音刷视频的，没字幕等于没说。',
      whyPro: '补 subtitle_presence，提升信息到达率与 F4；字幕不与口播矛盾。',
      expectedGain: { low: 3, high: 7, unit: '分', dimension: 'D-B', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号全片有字幕，卖点都能读到' },
      effort: '小', tags: ['visual', 'subtitle'], dedupeKey: 'no-subtitle',
      glossIds: ['subtitle', 'factor_visual', 'k6']
    },
    {
      id: 'VIS-03', stage: 'VIS', category: '画面', dimensionId: 'D-B', basePriority: 'P2',
      title: '字幕太满，挡住画面',
      trigger: { kind: 'feature', feature: 'subtitle_density', op: '>=', value: 3 },
      issuePlain: '满屏大字常驻，遮住上脸效果和产品细节，观众看不清画面证据。',
      issuePro: '专业依据：subtitle_density≥3（满屏大字/常驻）；建议关键帧配大字、其他时间保持中等密度（2 左右）。',
      evidenceHint: '看字幕是否遮挡人脸/产品关键区域。',
      howTo: { window: '证明时刻', visual: '证明时刻（上脸/对比）字幕缩小或放边角，只在关键句放大。', script: '（不增加话术，只调字幕位置与大小）' },
      rewrite: { before: '（满屏大字遮挡半张脸）', after: '（证明时刻字幕缩小到下方 1/5，关键数字才放大）' },
      whyPlain: '字幕是帮忙的，不是抢戏的。',
      whyPro: '优化字幕密度与画面信息主次，改善画面说服力与完播；不改变内容信息。',
      expectedGain: { low: 1, high: 3, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号字幕密度适中，关键信息大字、画面不遮挡' },
      effort: '小', tags: ['visual', 'subtitle'], dedupeKey: 'subtitle-dense',
      glossIds: ['subtitle', 'factor_visual']
    },
    {
      id: 'VIS-04', stage: 'VIS', category: '画面', dimensionId: 'D-B', basePriority: 'P1',
      title: '产品看不清（可见度低）',
      trigger: { kind: 'feature', feature: 'product_visibility', op: '<=', value: 1 },
      issuePlain: '产品在画面里很小或一闪而过，观众看不清包装/质地，也无法确认你卖的是哪款。',
      issuePro: '专业依据：product_visibility≤1（0 无 / 1 出现但小）；关键证明时刻建议手持近景或特写（2–3）。',
      evidenceHint: '看关键帧里产品占画面的比例与清晰度。',
      howTo: { window: 'S2 证明时刻', visual: '手持产品对镜头/质地特写，产品占画面 1/3–1/2，品牌名可见。', script: '「就是这瓶（举起对镜头）——你看这个质地。」' },
      rewrite: { before: '（产品在角落里一闪而过）', after: '（产品特写占半屏 + 品牌名可见 + 质地挤出展示）' },
      whyPlain: '看不清是什么，就没法被记住、也没法被搜到。',
      whyPro: '补产品可见度与近景比例，改善 F4 与进房后的选品效率；不影响合规。',
      expectedGain: { low: 2, high: 5, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号产品特写清晰、品牌可见（产品可见度 3）' },
      effort: '小', tags: ['visual', 'product'], dedupeKey: 'product-invisible',
      glossIds: ['product_visibility', 'factor_visual']
    },
    {
      id: 'VIS-05', stage: 'VIS', category: '画面', dimensionId: 'D-B', basePriority: 'P2',
      title: '没有真人出镜',
      trigger: { kind: 'feature', feature: 'face_presence', op: '==', value: 0 },
      issuePlain: '全程没有真人出镜，只有产品图/空镜，信任门槛更高；底妆类目尤其吃亏。',
      issuePro: '专业依据：face_presence=0；真人演示更容易建立信任，但关键仍是「证明时刻」，不是必须有人脸。',
      evidenceHint: '看关键帧有没有真人。',
      howTo: { window: 'S2 证明时刻', visual: '真人出镜做上脸/试色，哪怕只露半张脸。', script: '「我直接上脸给你看，不修图。」' },
      rewrite: { before: '（纯产品图+口播）', after: '（真人半脸 + 产品同框，实拍上妆）' },
      whyPlain: '真人上脸更有参考价值，观众会代入自己。',
      whyPro: '补 face_presence，提升画面说服力 F4；如为 AI 数字人需按平台规则标注。',
      expectedGain: { low: 1, high: 4, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['K1', 'K2', 'K3'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号真人口播+上妆演示，真人出镜充分' },
      effort: '中', tags: ['visual'], dedupeKey: 'no-face',
      glossIds: ['face_presence', 'factor_visual']
    },
    {
      id: 'VIS-06', stage: 'VIS', category: '画面', dimensionId: 'D-D', basePriority: 'P2',
      title: '镜头节奏太慢（长镜头/静态图）',
      trigger: { kind: 'feature', feature: 'visual_pace', op: '<=', value: 1 },
      issuePlain: '镜头长时间不动或停留在一张图，容易让人划走。',
      issuePro: '专业依据：visual_pace≤1（1 慢：长镜头/静态图）；健康切换率 0.15–0.45 次/秒（1s 抽样）。',
      evidenceHint: '看每 5 秒有几次镜头变化。',
      howTo: { window: '全片', visual: '每 2–4 秒换一个镜头；证明段落可放慢，但不要超过 5 秒不动。', script: '（不改变台词，只增加素材切换）' },
      rewrite: { before: '（一个长镜头 10 秒）', after: '（切成 3 个镜头：产品→上脸→结果，每 3 秒一个）' },
      whyPlain: '画面有变化，人才不容易划走。',
      whyPro: '改善镜头切换率与节奏代理，影响曝光承接（D-D）；不是为了快而快，证明段落需要停留。',
      expectedGain: { low: 1, high: 3, unit: '分', dimension: 'D-D', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 31, reason: '31 号 29 秒内镜头切换较密，节奏紧凑' },
      effort: '小', tags: ['visual', 'pace'], dedupeKey: 'pace-slow',
      glossIds: ['factor_visual', 'stage_s1']
    },
    /* --------------------------------------------- 维度短板（无特征时兜底） */
    {
      id: 'DIM-DA', stage: 'ALL', category: '结构', dimensionId: 'D-A', basePriority: 'P0',
      title: '导流份额是短板：内容没给出「为什么这条能带直播流量」',
      trigger: { kind: 'dim', dim: 'D-A', op: '<', value: 45 },
      issuePlain: '这条视频在「带来直播间流量」这件事上偏弱：内容有吸引力，但没有把「为什么现在要进直播间」讲成组合拳。',
      issuePro: '专业依据：D-A 维度分<45（同类百分位偏低）；份额由 I1 引流占比（0.832）+ I9 自然占比（0.168）构成，低分常对应进房钩子/机制缺失。',
      evidenceHint: '看 D-A 维度分与 I1 指标分，以及结尾 CTA 结构。',
      howTo: { window: '0–3 秒 + 结尾 3–5 秒', visual: '前 3 秒点名人群与利益，结尾给进房三件套。', script: '「（人群+问题）……想要同款机制，今晚 8 点进直播间，报视频多送小样。」' },
      rewrite: { before: '（有内容、无进房理由）', after: '（前 3 秒人群+利益）……（结尾）「今晚 8 点进直播间，报视频多送小样。」' },
      whyPlain: '份额低往往不是内容不好，而是「进房理由」没凑齐。',
      whyPro: '针对 D-A 的短板，补强「机制/证据 + 进房钩子」组合；不承诺具体涨幅。',
      expectedGain: { low: 4, high: 10, unit: '分', dimension: 'D-A', confidence: '中低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 31, reason: '31 号 D-A 77 分，是份额维度强的参考' },
      effort: '中', tags: ['dimension'], dedupeKey: 'dim-da-low',
      glossIds: ['dim_da', 'y_share']
    },
    {
      id: 'DIM-DB', stage: 'ALL', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P1',
      title: '引流效率是短板：看到的人多，进房的少',
      trigger: { kind: 'dim', dim: 'D-B', op: '<', value: 45 },
      issuePlain: '内容能触达人，但「看到→进房」的效率偏低，通常是人群不够精准或进房理由不够硬。',
      issuePro: '专业依据：D-B<45；D-B=0.314·I2 穿透率+0.686·I3 进房效率，提升重点是内容与目标人群的匹配度。',
      evidenceHint: '看 D-B 与 I2/I3 子分。',
      howTo: { window: 'S2 中段', visual: '补人群/肤质/色号适配字幕，证明段落对准同一人群。', script: '「黄一白选 01、自然白选 02；油皮选持妆版——对号入座再决定。」' },
      rewrite: { before: '「大家都适合，闭眼入。」', after: '「黄一白选 01、自然白选 02；油皮持妆版、干皮滋润版——按肤质对号入座。」' },
      whyPlain: '越精准，看到的人越可能真的进直播间。',
      whyPro: '补 shade_or_fit 与进房理由，改善 I3；I2 穿透率与份额负相关，不能单看。',
      expectedGain: { low: 3, high: 9, unit: '分', dimension: 'D-B', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号 D-B 83 分（进房效率强），可对照其精准信息' },
      effort: '中', tags: ['dimension'], dedupeKey: 'dim-db-low',
      glossIds: ['dim_db', 'i3_entry', 'shade_fit']
    },
    {
      id: 'DIM-DC', stage: 'ALL', category: 'CTA机制', dimensionId: 'D-C', basePriority: 'P1',
      title: '规模与承接是短板：人来了没被接住',
      trigger: { kind: 'dim', dim: 'D-C', op: '<', value: 45 },
      issuePlain: '引流的规模或进房后的承接偏弱：观众可能只是「看看」就划走，没停留、没互动、没成交。',
      issuePro: '专业依据：D-C<45；D-C=0.451·I4+0.242·I5+0.242·I6+0.065·I8，既受视频引导影响，也受直播承接影响。',
      evidenceHint: '看 D-C 与 I4/I5/I6 子分，以及是否有预约/专属动作。',
      howTo: { window: 'S3 后段 + 结尾', visual: '加预约/时间/专属动作贴片。', script: '「今晚 8 点开播，先点预约；进房报视频，我按你肤质帮你选。」' },
      rewrite: { before: '「进来看看。」', after: '「今晚 8 点开播，先点预约；进房报视频，我按你肤质帮你选。」' },
      whyPlain: '直播间接得住，前面导流来的流量才不浪费。',
      whyPro: '补机制/时间/预约与承接动作，改善 D-C；若 I5 缺失，需说明「承接质量数据不足」。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-C', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号 D-C 69.6 分（规模承接较强），可对照其机制与承接话术' },
      effort: '中', tags: ['dimension'], dedupeKey: 'dim-dc-low',
      glossIds: ['dim_dc', 'i5_retention']
    },
    {
      id: 'DIM-DD', stage: 'ALL', category: '画面', dimensionId: 'D-D', basePriority: 'P2',
      title: '流量能力是短板：曝光/首帧吸引力不足',
      trigger: { kind: 'dim', dim: 'D-D', op: '<', value: 45 },
      issuePlain: '视频曝光量偏低（没被平台推出去），前 3 秒的画面冲击与信息密度可能不够。',
      issuePro: '专业依据：D-D<45；D-D 主要是 I7 曝光 log10（权重仅 0.1096），只作控制项，不是导流 Y。',
      evidenceHint: '看 I7 曝光量级与首帧画面类型。',
      howTo: { window: '0–3 秒', visual: '首帧给结果/反差/大字，2–3 个镜头快切。', script: '「0–3 秒：半边脸对比 + 大字「8 小时不暗沉」。」' },
      rewrite: { before: '（静态产品图首帧）', after: '（半边脸对比 + 大字「8 小时不暗沉」+ 快切）' },
      whyPlain: '先被推出去，才有机会谈导流；但曝光不等于导流。',
      whyPro: '改善首帧信息密度与曝光承接（D-D）；不要把曝光当作导流效果指标。',
      expectedGain: { low: 2, high: 6, unit: '分', dimension: 'D-D', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号 D-D 86.6 分（曝光能力强），可对照其首帧' },
      effort: '小', tags: ['dimension', 'visual'], dedupeKey: 'dim-dd-low',
      glossIds: ['dim_dd', 'i7_exposure']
    },
    /* --------------------------------------------- 类别专属（K1–K6） */
    {
      id: 'ARCH-K1', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P0',
      title: 'K1 利益机制型：机制很强、证明偏弱',
      trigger: { kind: 'archetype', in: ['K1'] },
      issuePlain: '这条视频的打法是「靠福利/机制拉人」，最常见的问题是福利讲太多、产品证明太少——吸来的人容易只图便宜。',
      issuePro: '专业依据：K1 类核心特征是「机制强 + 证明弱」（G1：福利主导或机制≥2 且证明≤1）；类内权重份额最高（约 0.43–0.46），证明补强收益大。',
      evidenceHint: '看赠品/价格段与产品演示段的时长占比。',
      howTo: { window: 'S2 前 5–8 秒', visual: '先上脸/对比证明，再回到福利贴片。', script: '「先看效果——确认好用，我再告诉你今天拍一发六送什么。」' },
      rewrite: { before: '「拍一发六！送这么多！（20 秒福利）」', after: '「先看上脸效果（演示 5 秒）——确认好用，我再告诉你拍一发六送什么。」' },
      whyPlain: '机制型视频最容易「叫好不叫座」：人来了但不买。先证明再让利，进来的人质量更高。',
      whyPro: '调整 S2/S3 顺序与配比（证明前置、福利压缩到约 1/3），改善 D-A/D-C；机制本身保留，不做删减。',
      expectedGain: { low: 4, high: 10, unit: '分', dimension: 'D-B', confidence: '低-中' },
      applies: { archetypes: ['K1'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号同为 K1，但产品段有遮瑕/持妆/色号信息，结构更平衡' },
      effort: '中', tags: ['class'], dedupeKey: 'class-k1',
      glossIds: ['k1', 'benefit_led', 'proof_strength']
    },
    {
      id: 'ARCH-K2', stage: 'S4', category: '引导话术', dimensionId: 'D-A', basePriority: 'P0',
      title: 'K2 效果证明型：证明很强、行动理由偏弱',
      trigger: { kind: 'archetype', in: ['K2'] },
      issuePlain: '这条视频的打法是「靠效果/实测证明」，最容易漏的是「现在买/现在进直播间」的理由——观众觉得好，但没被推一把。',
      issuePro: '专业依据：K2 核心特征是证明力强（≥2）而机制/CTA 常偏弱；导流链路的后半段（S3/S4）是主要提升空间。',
      evidenceHint: '看结尾是否有 2 类机制 + 进房三件套。',
      howTo: { window: 'S3 后段 + 结尾 3–5 秒', visual: '机制与进房贴片同框，时间字幕清晰。', script: '「效果看完了，今天直播间拍一发六，算下来一件不到 30——点进直播间报视频再送小样。」' },
      rewrite: { before: '「效果就是这样，喜欢可以看看。」', after: '「效果看完了，今天直播间拍一发六，一件不到 30——点进直播间报视频再送小样。」' },
      whyPlain: '东西好也要给一个「现在行动」的理由，否则观众会先收藏。',
      whyPro: '补 S3 机制（2 类以上）与 S4 三件套，改善 D-A 与意图等级；注意价格/赠品与直播间一致。',
      expectedGain: { low: 4, high: 10, unit: '分', dimension: 'D-A', confidence: '低-中' },
      applies: { archetypes: ['K2'], intents: ['*'] },
      reference: { fid: 31, reason: '31 号同为 K2 且结尾有进房指令，可对照其机制段' },
      effort: '中', tags: ['class'], dedupeKey: 'class-k2',
      glossIds: ['k2', 'mechanism_strength', 'cta_strength']
    },
    {
      id: 'ARCH-K3', stage: 'S1', category: '钩子', dimensionId: 'D-A', basePriority: 'P1',
      title: 'K3 教程演示型：教程易收藏、导流偏弱',
      trigger: { kind: 'archetype', in: ['K3'] },
      issuePlain: '教程型内容容易被收藏，但观众看完「学会了」就走了——缺少一个「进直播间」的理由。',
      issuePro: '专业依据：K3（n=4，prior_only_uncalibrated），A+B 意图仅 1/4；教程型的导流链路天然偏弱，需要主动设计承接。',
      evidenceHint: '看前 3 秒是否先给结果、结尾是否把完整版搬进直播间。',
      howTo: { window: '0–3 秒 + 结尾', visual: '开头先给上妆结果，结尾切直播间画面/贴片。', script: '「手残党 30 秒学会——完整步骤和选色答疑在直播间，点进来我按你肤质配色号。」' },
      rewrite: { before: '「今天教大家一个底妆手法……（结尾）就到这里。」', after: '「手残党 30 秒学会——完整步骤和选色答疑在直播间，点进来我按你肤质配色号。」' },
      whyPlain: '教程让人「学会就走」，要给他一个「进直播间还有更多」的理由。',
      whyPro: '结论前置 + 直播承接，改善 K3 的导流链路；K3 类内权重未校准，建议只作方向参考。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-A', confidence: '低' },
      applies: { archetypes: ['K3'], intents: ['*'] },
      reference: { fid: 49, reason: '49 号是 K3 且为 A 档，可作教程型承接参考' },
      effort: '中', tags: ['class'], dedupeKey: 'class-k3',
      glossIds: ['k3', 'stage_s1', 'stage_s4']
    },
    {
      id: 'ARCH-K4', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P0',
      title: 'K4 剧情/情绪型：剧情好看，产品没落地',
      trigger: { kind: 'archetype', in: ['K4'] },
      issuePlain: '剧情/情绪占了大部分时长，产品证据只有一两句——观众记住了故事，却没记住卖什么、为什么买。',
      issuePro: '专业依据：K4（n=6，prior_only）：流量可能强、产品证明弱；剧情高潮后 3 秒内要切产品证据，否则导流效率低。',
      evidenceHint: '看剧情高潮后有没有产品证据与行动理由。',
      howTo: { window: '剧情高潮后 3 秒内', visual: '情绪落点直接切产品特写/上脸对比。', script: '「（剧情反转）……所以我直接拿它做了半边脸实测，你自己看差别。」' },
      rewrite: { before: '（剧情高潮结束，直接结束）', after: '「（反转）……所以我直接拿它做了半边脸实测——这边上过、这边没上，你看差别。」' },
      whyPlain: '剧情负责让人看下去，产品负责让人行动；两者要接上。',
      whyPro: '剧情落产品 + 行动理由，改善 K4 的 D-B/D-C；剧情不应被删，而是缩短并接到证据。',
      expectedGain: { low: 4, high: 10, unit: '分', dimension: 'D-B', confidence: '低-中' },
      applies: { archetypes: ['K4'], intents: ['*'] },
      reference: { fid: 33, reason: '33 号是 K4 且 A 档，可作为剧情+证明结合的参考' },
      effort: '中', tags: ['class'], dedupeKey: 'class-k4',
      glossIds: ['k4', 'stage_s2', 'proof_strength']
    },
    {
      id: 'ARCH-K5', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P1',
      title: 'K5 真人种草型：信任有，可验证证据少',
      trigger: { kind: 'archetype', in: ['K5'] },
      issuePlain: '真人分享的信任感有，但「我用着好」不是证据——缺具体色号、持妆时长、前后对比这些可核对信息。',
      issuePro: '专业依据：K5（n=3，全在 E 批，prior_only）：信任强、证据/机制中等；补 1–2 个可验证证据是主要提升方向。',
      evidenceHint: '数一数视频里有多少「可核对」的具体信息。',
      howTo: { window: 'S2 中段 3–5 秒', visual: '补色号试色/8 小时实拍/前后对比，至少一个。', script: '「我自用半年，黄一白选 01；今天直接给你看 8 小时后的鼻翼。」' },
      rewrite: { before: '「我用着真的很好，姐妹们冲。」', after: '「我自用半年，黄一白选 01；今天直接给你看 8 小时后的鼻翼（实拍）。」' },
      whyPlain: '信任是基础，证据才是下单理由。',
      whyPro: '补可验证证明 + 明确行动，改善 K5 的 D-B/D-C；K5 类内权重未校准，结论只作方向参考。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['K5'], intents: ['*'] },
      reference: { fid: 53, reason: '53 号是 K5，自用/家人背书信息较充分（证据可再具体）' },
      effort: '中', tags: ['class'], dedupeKey: 'class-k5',
      glossIds: ['k5', 'proof_strength', 'shade_fit']
    },
    {
      id: 'ARCH-K6', stage: 'VIS', category: '画面', dimensionId: 'D-A', basePriority: 'P0',
      title: 'K6 无口播纯画面型：信息密度低、没有行动指令',
      trigger: { kind: 'archetype', in: ['K6'] },
      issuePlain: '没有口播，卖点和行动理由只能靠字幕/贴片承载；如果字幕也没给，观众看完不知道产品好在哪、去哪买。',
      issuePro: '专业依据：K6（n=2，意图常为 UNKNOWN，无 I1 覆盖、不参与校准）；信息只能靠画面+字幕承载，缺字幕等于缺全部文本信息。',
      evidenceHint: '看有没有 3 屏关键字幕：人群+效果、参数/成分、进房指令。',
      howTo: { window: '3 屏字幕 + 结尾 2 秒贴片', visual: '屏1 人群+效果、屏2 参数/成分、屏3 进房指令；结尾固定贴片。', script: '屏1「黄黑皮也敢用的底妆」→ 屏2「30s 成膜·持妆 8h」→ 屏3「今晚 8 点进直播间·报视频送小样」。' },
      rewrite: { before: '（纯音乐+产品展示，无字幕）', after: '屏1「黄黑皮也敢用的底妆」→ 屏2「30s 成膜·持妆 8h」→ 屏3「今晚 8 点进直播间·报视频送小样」' },
      whyPlain: '没有口播，字幕就是你的「嘴」；不写字，观众什么都收不到。',
      whyPro: '用字幕承载人群/证据/CTA，改善 K6 的信息密度与导流链路；样本极少，结论仅作方向参考。',
      expectedGain: { low: 5, high: 12, unit: '分', dimension: 'D-A', confidence: '低-中' },
      applies: { archetypes: ['K6'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号字幕/贴片信息承载充分，可作纯画面型字幕设计的参考' },
      effort: '中', tags: ['class', 'subtitle'], dedupeKey: 'class-k6',
      glossIds: ['k6', 'subtitle', 'cta_strength']
    },
    /* --------------------------------------------- 结构/数据通用 */
    {
      id: 'ALL-01', stage: 'ALL', category: '结构', dimensionId: 'D-A', basePriority: 'P0',
      title: '四阶段不完整：导流链路缺段',
      trigger: { kind: 'feature', feature: 'stage_completeness', op: '<', value: 4 },
      issuePlain: '一条导流视频该有的四段（钩子→产品介绍→机制→进房引导）没有齐，缺哪段哪段就没有作用。',
      issuePro: '专业依据：stage_completeness<4；缺 S4 几乎必然封顶 B（链路断裂），缺 S3 少购买理由；补齐优先补 S3/S4。',
      evidenceHint: '看时间轴四段是否都有实质内容。',
      howTo: { window: '缺的段补 3–5 秒', visual: '缺 S3 补机制贴片；缺 S4 补进房贴片。', script: '缺 S4 时补「今晚 8 点进直播间报视频多送小样」；缺 S3 时补「拍一发六+价格锚点」。' },
      rewrite: { before: '（钩子→产品→结束）', after: '（钩子→产品→机制→进房引导）' },
      whyPlain: '四段像流水线，少一段就断一处。',
      whyPro: '补齐四阶段完整度，直接改善结构效率与导流链路；优先修 S3/S4，避免只加钩子。',
      expectedGain: { low: 4, high: 10, unit: '分', dimension: 'D-A', confidence: '中低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号四阶段齐全（完整度 4/4），可作结构参考' },
      effort: '中', tags: ['structure'], dedupeKey: 'stage-incomplete',
      glossIds: ['stage_completeness', 'stage_s3', 'stage_s4']
    },
    {
      id: 'ALL-02', stage: 'ALL', category: '结构', dimensionId: 'D-B', basePriority: 'P1',
      title: '视频太短，信息不够支撑判断',
      trigger: { kind: 'feature', feature: 'duration_s', op: '<', value: 10 },
      issuePlain: '不到 10 秒，很难把「人群+产品+证据+行动」讲清，观众还没被说服就结束了。',
      issuePro: '专业依据：duration<10s；效果好的样本大致 10–113 秒（中位约 59 秒），过短通常证据不足。',
      evidenceHint: '看时长与四阶段完整度。',
      howTo: { window: '扩到 20–45 秒', visual: '保留钩子，补 5–8 秒证明与 3–5 秒进房引导。', script: '（保留原钩子，后面补「给你看个证据」+ 结尾三件套）' },
      rewrite: { before: '（8 秒纯展示）', after: '（8 秒展示 + 8 秒演示对比 + 4 秒机制/进房 = 约 20 秒）' },
      whyPlain: '时间太短，观众来不及被说服。',
      whyPro: '适度加长并补证明/CTA，改善 D-B 与结构；不是越长越好，重点是信息增量。',
      expectedGain: { low: 2, high: 5, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号 54 秒，产品证明与机制都讲完了' },
      effort: '中', tags: ['structure', 'duration'], dedupeKey: 'too-short',
      glossIds: ['duration', 'stage_completeness']
    },
    {
      id: 'ALL-03', stage: 'ALL', category: '结构', dimensionId: 'D-D', basePriority: 'P2',
      title: '视频太长，缺少信息增量',
      trigger: { kind: 'feature', feature: 'duration_s', op: '>', value: 90 },
      issuePlain: '超过 90 秒，如果每 10 秒没有新信息，观众容易中途划走，完播和进房都会受影响。',
      issuePro: '专业依据：duration>90s 需每 10 秒有信息增量；长视频要检查是否有重复卖点/重复福利。',
      evidenceHint: '按 10 秒切段，看每段是否带来新信息。',
      howTo: { window: '全片', visual: '删掉重复卖点/重复福利，保留「钩子→一个证明→一个机制→进房」。', script: '（把重复的「好用/绝了」删掉，换成具体证据一句）' },
      rewrite: { before: '（107 秒，其中 30 秒重复夸好用）', after: '（压到 60–90 秒：钩子 5s + 证明 25s + 机制 10s + 进房 5s + 余量）' },
      whyPlain: '观众耐心有限，重复会加速划走。',
      whyPro: '压缩重复内容、保持信息增量，改善完播与 D-D/D-B；不是强制压到某一秒数。',
      expectedGain: { low: 1, high: 4, unit: '分', dimension: 'D-D', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 53, reason: '53 号时长 107 秒，可作为「长视频检查信息增量」的对照' },
      effort: '中', tags: ['structure', 'duration'], dedupeKey: 'too-long',
      glossIds: ['duration', 'factor_structure']
    },
    {
      id: 'ALL-04', stage: 'ALL', category: '结构', dimensionId: '', basePriority: 'P1',
      title: '数据覆盖率不足：先补数据再下结论',
      trigger: { kind: 'feature', feature: 'coverage', op: '<', value: 0.75 },
      issuePlain: '这条视频的实测数据不全（覆盖率 <75%），对应维度用了内容代理，分数只能当「方向参考」。',
      issuePro: '专业依据：coverage<0.75 时 DEI 标为无效/低置信；缺失指标不按 0 分处理，维度内按可用权重归一化。',
      evidenceHint: '看报告里缺失指标与维度来源（measured/proxy/blend）。',
      howTo: { window: '下一次数据采集', visual: '（不属于视频改动）补采引流占比/进房效率/承接质量等截图。', script: '（补数据后重算，再决定是否按此结论做动作）' },
      rewrite: { before: '（按低置信分数直接改内容）', after: '（先补 I1/I3/I5 数据 → 重算 → 再排 P0/P1）' },
      whyPlain: '数据不全时，分数低可能只是「没测到」，不一定是内容差。',
      whyPro: '提升覆盖率后重算，避免用代理分做过度解读；报告应披露 measured/proxy/blend 来源。',
      expectedGain: { low: 0, high: 0, unit: '分', dimension: '', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号覆盖率 1.0，可作「数据完整」的对照' },
      effort: '小', tags: ['data'], dedupeKey: 'coverage-low',
      glossIds: ['coverage', 'dei_valid', 'missing_indicator']
    },
    {
      id: 'ALL-05', stage: 'ALL', category: '结构', dimensionId: '', basePriority: 'P2',
      title: '置信度偏低：建议人工复核后再执行',
      trigger: { kind: 'feature', feature: 'confidence', op: '<', value: 0.6 },
      issuePlain: '本次结论的置信度偏低（类别判定或数据覆盖有折扣），建议先人工复核内容形态，再按建议执行。',
      issuePro: '专业依据：confidence<0.6（低），常见原因：双标签、规则法类别低置信、缺失字段多、代理指标占比高。',
      evidenceHint: '看报告 flags：CLASS_LOW_CONFIDENCE / MISSING_INDICATORS。',
      howTo: { window: '人工复核', visual: '（不属于视频改动）人工确认类别与关键指标后再选 P0。', script: '（复核问题：这条主要靠机制/证明/教程/剧情/真人/纯画面？）' },
      rewrite: { before: '（直接照 AI 建议大改）', after: '（先人工确认类别与缺失数据，再执行 P0；一次只改一处）' },
      whyPlain: '结论不确定时，别一次改太多，先小步验证。',
      whyPro: '低置信时降级使用建议（方向参考），避免把规则法误判当成强结论。',
      expectedGain: { low: 0, high: 0, unit: '分', dimension: '', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 53, reason: '53 号属于 K5 小类（类内权重仅先验），同类建议只作方向参考' },
      effort: '小', tags: ['data'], dedupeKey: 'confidence-low',
      glossIds: ['confidence', 'class_weight', 'dual_label']
    }
    /*__ADVICE_PART2__*/
  ];

  /* ---------------------------------------------------------------------
     兜底建议池：只在命中数 < opts.min（默认 8）时按需补足；
     均为通用、低风险的「下一件可做的事」，不参与常规匹配。
     --------------------------------------------------------------------- */
  var fallbacks = [
    {
      id: 'F-01', stage: 'S1', category: '钩子', dimensionId: 'D-D', basePriority: 'P1', fallback: true,
      title: '把「你」写进前 3 秒',
      trigger: { kind: 'always' },
      issuePlain: '一条视频如果前 3 秒没让观众觉得「在说我」，后面再详细也很难留住人。',
      issuePro: '通用优化项：人群点名 + 具象痛点 + 结果前置，是低风险、可快速验证的改法。',
      evidenceHint: '看开场 3 秒有没有「人群词 + 痛点/利益」。',
      howTo: { window: '0–3 秒', visual: '首帧给结果画面，字幕大字写人群词。', script: '「（人群）+（问题）+ 这条看完有答案。」' },
      rewrite: { before: '「大家好，今天分享一款产品。」', after: '「（人群）姐妹注意：这条专门讲你的（问题）。」' },
      whyPlain: '让观众第一眼觉得「说的是我」，是停留的前提。',
      whyPro: '人群点名与痛点具象化能提升内容匹配度；不承诺具体涨幅。',
      expectedGain: { low: 1, high: 4, unit: '分', dimension: 'D-D', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号开头点名人群与卖点' },
      effort: '小', tags: ['hook'], dedupeKey: 'hook-audience',
      glossIds: ['stage_s1', 'hook_strength']
    },
    {
      id: 'F-02', stage: 'S2', category: '产品介绍', dimensionId: 'D-B', basePriority: 'P1', fallback: true,
      title: '再补一个「亲眼看到」的证据',
      trigger: { kind: 'always' },
      issuePlain: '不管现在证据多不多，加一个可核对的小演示，通常都是低成本的提升。',
      issuePro: '通用优化项：演示/对比/具体数字任选其一，补足证明力。',
      evidenceHint: '选一个最容易拍、最可核对的卖点做演示。',
      howTo: { window: 'S2 中段 3–5 秒', visual: '上脸/试色/刮蹭/喷水任选一个，同框对比。', script: '「现在直接给你看——（动作），这就是结果。」' },
      rewrite: { before: '「效果很好，你们试试就知道。」', after: '「现在直接给你看：左边没用、右边用了，同一光线。」' },
      whyPlain: '眼见为实，一个动作胜过十句形容。',
      whyPro: '补充可核对证据，提升证明力与进房效率；避免编造不可验证数据。',
      expectedGain: { low: 2, high: 6, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 47, reason: '47 号全程有上妆演示与对比' },
      effort: '小', tags: ['proof'], dedupeKey: 'proof-weak',
      glossIds: ['proof_strength', 'demo_proof']
    },
    {
      id: 'F-03', stage: 'S3', category: 'CTA机制', dimensionId: 'D-A', basePriority: 'P1', fallback: true,
      title: '给「现在买」再加一类理由',
      trigger: { kind: 'always' },
      issuePlain: '只有价格或只有赠品，理由单薄；再加一类（试用保障/容量折算/限时），行动力会更强。',
      issuePro: '通用优化项：机制强度 2→3 的常见路径是多机制叠加 + 真实紧迫感。',
      evidenceHint: '数一数视频里给了几类购买理由。',
      howTo: { window: 'S3 中段 5–8 秒', visual: '价格/赠品/保障做成 3 个贴片依次出现，与口播同步。', script: '「拍一发六 + 30ml 大瓶折算不到 30 + 先用试用装，不满意可退。」' },
      rewrite: { before: '「今天有活动，很划算。」', after: '「拍一发六，30ml 折算一件不到 30；先拿试用装试色，不满意可退。」' },
      whyPlain: '理由多一层，犹豫就少一分；但要真实、和直播间一致。',
      whyPro: '机制力 F3 提升（机制强度 2→3），改善行动理由；不得虚构赠品/价格。',
      expectedGain: { low: 2, high: 6, unit: '分', dimension: 'D-A', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号机制强（赠品/价格/紧迫都齐），可作为机制组合参考' },
      effort: '小', tags: ['mechanism'], dedupeKey: 'mechanism-weak',
      glossIds: ['mechanism_strength', 'stage_s3']
    },
    {
      id: 'F-04', stage: 'S4', category: '引导话术', dimensionId: 'D-A', basePriority: 'P1', fallback: true,
      title: '结尾补「进房三件套」',
      trigger: { kind: 'always' },
      issuePlain: '结尾只说「喜欢可以看看」，没有明确进直播间指令、时间和专属福利——导流链路就断了。',
      issuePro: '通用优化项：S4 三件套 = 机制一句 + 进房指令一句 + 时间/专属福利一句。',
      evidenceHint: '听最后 3–5 秒有没有「进直播间 + 时间 + 专属」。',
      howTo: { window: '最后 3–5 秒', visual: '左下角箭头/直播间贴片 + 时间字幕。', script: '「现在点左下角进直播间，报视频再送小样，今晚 8 点等你。」' },
      rewrite: { before: '「喜欢的话可以看看哦。」', after: '「现在点左下角进直播间，报视频再送小样，今晚 8 点等你。」' },
      whyPlain: '观众不知道去哪、为什么现在去，就不会行动。',
      whyPro: '补 cta_live_instruction + cta_time_info + cta_exclusive，提升引导强度与意图等级；不得虚假承诺。',
      expectedGain: { low: 3, high: 8, unit: '分', dimension: 'D-A', confidence: '低-中' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 31, reason: '31 号结尾有明确进房指令' },
      effort: '小', tags: ['cta'], dedupeKey: 'no-live-instruction',
      glossIds: ['cta_strength', 'stage_s4', 'intent']
    },
    {
      id: 'F-05', stage: 'VIS', category: '画面', dimensionId: 'D-B', basePriority: 'P2', fallback: true,
      title: '关键证明时刻给产品特写',
      trigger: { kind: 'always' },
      issuePlain: '讲效果时画面没有给到产品/上脸特写，观众看不清到底在用什么。',
      issuePro: '通用优化项：产品可见度 2→3（特写+包装），证明时刻画面占比不低于 1/2。',
      evidenceHint: '看证明段落产品在画面里占多大。',
      howTo: { window: '证明时刻 2–3 秒', visual: '产品/上脸占画面 1/2，价格贴片退到角标。', script: '「看这里（特写）——就是这瓶的质地。」' },
      rewrite: { before: '（产品小图 + 口播）', after: '（产品+上脸特写占半屏，口播同步）' },
      whyPlain: '让人看清在用什么、效果长什么样。',
      whyPro: '补产品可见度与近景比例，提升画面力 F4；不影响合规。',
      expectedGain: { low: 1, high: 4, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 号产品特写充足（画面力 90）' },
      effort: '小', tags: ['visual'], dedupeKey: 'fb-closeup',
      glossIds: ['product_visibility', 'factor_visual']
    },
    {
      id: 'F-06', stage: 'ALL', category: '结构', dimensionId: 'D-B', basePriority: 'P2', fallback: true,
      title: '一条视频只打一个主卖点',
      trigger: { kind: 'always' },
      issuePlain: '卖点太多，观众记不住；选定一个主卖点，其余一句话带过。',
      issuePro: '通用优化项：info_focus 1→2（单点打透），提升记忆与转化。',
      evidenceHint: '看口播里重复出现最多的关键词是哪一个。',
      howTo: { window: '全片', visual: '主卖点配最长证据；其他卖点贴片带过。', script: '「这条只讲一件事：（主卖点）。」' },
      rewrite: { before: '「它遮瑕、持妆、养肤、防水、控油……」', after: '「这条只讲一件事：8 小时不暗沉。（演示）其它参数最后一句带过。」' },
      whyPlain: '记住一个卖点，才可能为了它进直播间。',
      whyPro: '提升卖点聚焦度，降低信息过载；不承诺涨幅。',
      expectedGain: { low: 1, high: 4, unit: '分', dimension: 'D-B', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 31, reason: '31 号围绕单一卖点展开' },
      effort: '小', tags: ['structure'], dedupeKey: 'fb-focus',
      glossIds: ['info_focus', 'factor_structure']
    },
    {
      id: 'F-07', stage: 'VIS', category: '钩子', dimensionId: 'D-D', basePriority: 'P2', fallback: true,
      title: '前 3 秒让画面动起来',
      trigger: { kind: 'always' },
      issuePlain: '前 3 秒是静态图或长镜头，缺乏变化，容易被划走。',
      issuePro: '通用优化项：前 3 秒 2–3 个镜头，切换率健康区间 0.15–0.45 次/秒。',
      evidenceHint: '数一数前 3 秒有几个镜头。',
      howTo: { window: '0–3 秒', visual: '2–3 个快切镜头：结果→产品→痛点画面。', script: '（配快节奏字幕，不用长句）' },
      rewrite: { before: '（静态产品图 3 秒）', after: '（快切：半脸对比 → 产品特写 → 卡粉画面）' },
      whyPlain: '画面有变化，人才愿意继续看。',
      whyPro: '提升首帧动态与信息密度，改善曝光承接；但不等于导流效果。',
      expectedGain: { low: 1, high: 3, unit: '分', dimension: 'D-D', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 15, reason: '15 号节奏偏慢，可对照 31 号的快切节奏' },
      effort: '小', tags: ['visual', 'hook'], dedupeKey: 'firstframe-motion',
      glossIds: ['factor_visual', 'stage_s1']
    },
    {
      id: 'F-08', stage: 'S4', category: '引导话术', dimensionId: 'D-A', basePriority: 'P2', fallback: true,
      title: '开场 10 秒埋一次轻引导',
      trigger: { kind: 'always' },
      issuePlain: '如果只有结尾才提直播间，中途被划走的人就再也回不来了。',
      issuePro: '通用优化项：二段式 CTA，开场 10 秒轻引导（完整试色/福利在直播间）+ 结尾强指令。',
      evidenceHint: '看 10–15 秒处有没有一句轻引导。',
      howTo: { window: '10 秒左右', visual: '字幕小角标「直播间有完整试色」。', script: '「完整试色和福利在直播间，先看完这条。」' },
      rewrite: { before: '（前 50 秒完全不提直播间）', after: '「完整试色和福利在直播间，先看完这条（10s）……（结尾）现在点进直播间。」' },
      whyPlain: '给中途来的人一个「待会儿去哪」的提示。',
      whyPro: '二段式 CTA 提升 cta 召回；注意别打断内容节奏。',
      expectedGain: { low: 1, high: 3, unit: '分', dimension: 'D-A', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['A', 'B', 'B1', 'B2'] },
      reference: { fid: 47, reason: '47 号 13 秒就出现第一次进房引导' },
      effort: '小', tags: ['cta'], dedupeKey: 'fb-early-cta',
      glossIds: ['cta_strength', 'stage_s4']
    },
    {
      id: 'F-09', stage: 'S4', category: '引导话术', dimensionId: 'D-C', basePriority: 'P2', fallback: true,
      title: '给直播间接得住的承诺',
      trigger: { kind: 'always' },
      issuePlain: '观众进房后能获得什么？预约、专属价、一对一选色——说清楚，承接更稳。',
      issuePro: '通用优化项：机制/库存/时间 + 直播承接动作（预约/专属），改善 D-C 规模与承接。',
      evidenceHint: '看结尾有没有「进房后能得到什么」。',
      howTo: { window: '结尾 3–5 秒', visual: '预约按钮/时间贴片。', script: '「今晚 8 点开播，点关注+预约；进房报视频，我按你的肤质帮你选色号。」' },
      rewrite: { before: '「进直播间看看吧。」', after: '「点关注+预约，今晚 8 点开播；进房报视频，我按你肤质帮你选色号。」' },
      whyPlain: '让观众知道进房之后有「专门为他准备的东西」。',
      whyPro: '补直播承接动作与时间信息，改善 D-C；不得虚构库存/优惠。',
      expectedGain: { low: 2, high: 5, unit: '分', dimension: 'D-C', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['A', 'B', 'B1', 'B2'] },
      reference: { fid: 15, reason: '15 号结尾有「点进直播间+专属价」承接动作' },
      effort: '小', tags: ['cta', 'retention'], dedupeKey: 'fb-retention',
      glossIds: ['stage_s4', 'i5_retention']
    },
    {
      id: 'F-10', stage: 'ALL', category: '结构', dimensionId: 'D-B', basePriority: 'P2', fallback: true,
      title: '改完复测：一次只改一个变量',
      trigger: { kind: 'always' },
      issuePlain: '一次改太多，就不知道是哪一处起了作用；下次还是只能靠感觉。',
      issuePro: '通用优化项：A/B 思路——同一素材只改 1 处（钩子/证明/CTA），发布后对比同批次指标。',
      evidenceHint: '建立「改动前 vs 改动后」两版素材，控制变量。',
      howTo: { window: '下次发布', visual: '同一脚本只换一处，其他保持一致。', script: '（记录：改了哪一句、对应哪个指标）' },
      rewrite: { before: '（一次把钩子、证明、结尾全换掉）', after: '（只换钩子，其他不动；对比同批次进房效率）' },
      whyPlain: '一次只改一处，才知道什么真的有用。',
      whyPro: '控制变量才能把指标变化归因到内容改动；小样本下不要用单条结果下强结论。',
      expectedGain: { low: 0, high: 0, unit: '分', dimension: '', confidence: '低' },
      applies: { archetypes: ['*'], intents: ['*'] },
      reference: { fid: 43, reason: '43 与 15 同为 K1 机制型，可作同类别对照参考' },
      effort: '小', tags: ['method'], dedupeKey: 'fb-abtest',
      glossIds: ['sensitivity', 'l1']
    }
  ];

  /* ======================================================================
     分析结果归一化（兼容产品归一化对象与 skill score_v2 原始 JSON）
     ====================================================================== */
  var DIMS = ['D-A', 'D-B', 'D-C', 'D-D'];
  function num(v) {
    if (v === null || v === undefined || v === '') { return null; }
    var n = Number(v);
    return isFinite(n) ? n : null;
  }
  function firstDefined() {
    for (var i = 0; i < arguments.length; i++) {
      if (arguments[i] !== null && arguments[i] !== undefined && arguments[i] !== '') { return arguments[i]; }
    }
    return null;
  }
  function isArr(x) { return Object.prototype.toString.call(x) === '[object Array]'; }
  function flattenFeatures(a) {
    var out = {};
    function walk(obj) {
      if (!obj || typeof obj !== 'object' || isArr(obj)) { return; }
      for (var k in obj) {
        if (!Object.prototype.hasOwnProperty.call(obj, k)) { continue; }
        var v = obj[k];
        if (typeof v === 'number' || typeof v === 'boolean') { out[k] = v; }
        else if (typeof v === 'string') { out[k] = v; }
        else if (v && typeof v === 'object' && !isArr(v)) { walk(v); }
      }
    }
    walk(a.features);
    if (a.input && a.input.features) { walk(a.input.features); }
    return out;
  }
  function computeShares(a, ctx) {
    var tl = a.stage_timeline || a.timeline;
    var duration = num(firstDefined(ctx.features.duration_s, a.duration_s, a.duration));
    if (!isArr(tl) || !tl.length) { return; }
    var maxEnd = 0, byStage = {};
    tl.forEach(function (st) {
      if (!st || !st.stage) { return; }
      var s = num(st.start), e = num(st.end);
      if (e != null && e > maxEnd) { maxEnd = e; }
      if (!byStage[st.stage]) { byStage[st.stage] = 0; }
      if (s != null && e != null) { byStage[st.stage] += (e - s); }
    });
    if (!duration || duration <= 0) { duration = maxEnd; }
    if (!duration || duration <= 0) { return; }
    ctx.features.duration_s = duration;
    if (ctx.features.hook_share == null && byStage.S1 != null) { ctx.features.hook_share = byStage.S1 / duration; }
    if (ctx.features.intro_share == null && byStage.S2 != null) { ctx.features.intro_share = byStage.S2 / duration; }
    if (ctx.features.cta_share == null) {
      ctx.features.cta_share = ((byStage.S3 || 0) + (byStage.S4 || 0)) / duration;
    }
    if (ctx.features.stage_completeness == null) {
      var count = 0;
      ['S1', 'S2', 'S3', 'S4'].forEach(function (s) { if (byStage[s] != null && byStage[s] > 0) { count++; } });
      ctx.features.stage_completeness = count;
    }
  }
  function analyze(analysis) {
    var a = analysis || {};
    var ctx = {
      raw: a,
      fid: firstDefined(a.fid, a.video_id, a.id),
      score: null, tierCode: null, archetype: null, intent: null,
      dims: {}, factors: {}, features: flattenFeatures(a), indicators: {},
      flags: [], coverage: null, confidence: null, mixed: 0, secondary: null
    };
    var deiObj = (a.dei && typeof a.dei === 'object') ? a.dei : null;
    ctx.score = num(typeof a.dei === 'number' ? a.dei : firstDefined(deiObj && deiObj.score, a.dei_score));
    var cls = (a.class && typeof a.class === 'object') ? a.class : {};
    var archeObj = (cls.archetype && typeof cls.archetype === 'object') ? cls.archetype : {};
    var intentObj = (cls.intent && typeof cls.intent === 'object') ? cls.intent : {};
    ctx.archetype = firstDefined(a.archetype, cls.id, cls.primary, archeObj.primary, archeObj.id);
    ctx.intent = firstDefined(a.intent, a.intent_id, cls.intent_id, intentObj.primary, intentObj.id);
    ctx.intentFamily = (ctx.intent === 'B1' || ctx.intent === 'B2') ? 'B' : ctx.intent;
    ctx.mixed = num(firstDefined(cls.mixed, a.dual_label, a.mixed)) || 0;
    ctx.secondary = firstDefined(cls.secondary, a.archetype_secondary, a.secondary);
    ctx.tierCode = firstDefined(a.tier, a.dei_tier, deiObj && deiObj.tier);
    if (a.dims && typeof a.dims === 'object') {
      DIMS.forEach(function (d) { ctx.dims[d] = num(a.dims[d]); });
    }
    if (isArr(a.dimensions)) {
      a.dimensions.forEach(function (d) {
        if (!d) { return; }
        var key = d.id || d.key;
        if (DIMS.indexOf(key) >= 0) { ctx.dims[key] = num(firstDefined(d.score, d.value)); }
      });
    }
    if (isArr(a.content_factors)) {
      a.content_factors.forEach(function (f) {
        if (f && f.id) { ctx.factors[f.id] = num(f.score); }
      });
    } else if (a.factors && typeof a.factors === 'object') {
      for (var fk in a.factors) { ctx.factors[fk] = num(a.factors[fk]); }
    }
    function addIndicator(it) {
      if (!it || !it.id) { return; }
      var s = num(firstDefined(it.score, it.pct, it.value));
      ctx.indicators[it.id] = { id: it.id, score: s, available: it.available !== false && s != null };
    }
    if (isArr(a.indicators)) { a.indicators.forEach(addIndicator); }
    else if (a.indicators && typeof a.indicators === 'object') {
      for (var ik in a.indicators) { addIndicator(Object.assign({ id: ik }, a.indicators[ik])); }
    }
    ctx.coverage = num(firstDefined(deiObj && deiObj.coverage, a.dei_coverage, a.coverage));
    ctx.confidence = num(firstDefined(a.confidence && typeof a.confidence === 'object' ? a.confidence.value : a.confidence, a.conf));
    if (isArr(a.flags)) { a.flags.forEach(function (f) { var c = (f && f.code) || f; if (c) { ctx.flags.push(c); } }); }
    if (isArr(a.data_flags)) { a.data_flags.forEach(function (f) { if (f && ctx.flags.indexOf(f) < 0) { ctx.flags.push(f); } }); }
    if (ctx.coverage != null) { ctx.features.coverage = ctx.coverage; }
    if (ctx.confidence != null) { ctx.features.confidence = ctx.confidence; }
    computeShares(a, ctx);
    if (ctx.features.first_cta_ratio == null && ctx.features.first_cta_time_s != null && ctx.features.duration_s) {
      ctx.features.first_cta_ratio = ctx.features.first_cta_time_s / ctx.features.duration_s;
    }
    if (!ctx.tierCode && ctx.score != null) {
      ctx.tierCode = ctx.score >= 67.04 ? 'S' : ctx.score >= 54.9 ? 'A' : ctx.score >= 46.02 ? 'B' : ctx.score >= 38.52 ? 'C' : 'D';
    }
    return ctx;
  }

  /* 因子缺省换算：与 skill 的 F1–F5 公式一致（用于只有 features 的输入） */
  function factorScore(ctx, factorId) {
    if (ctx.factors[factorId] != null) { return ctx.factors[factorId]; }
    var f = ctx.features;
    function v(x) { return num(x) == null ? 0 : num(x); }
    var score = null;
    switch (factorId) {
      case 'F1_hook': score = v(f.hook_strength) / 3 * 100; break;
      case 'F2_proof':
        score = v(f.proof_strength) / 3 * 50 + v(f.has_demo_proof) * 20 + v(f.has_comparison) * 15 + v(f.has_specific_number) * 15; break;
      case 'F3_mechanism':
        score = v(f.mechanism_strength) / 3 * 50 + v(f.has_gift_bundle) * 20 + v(f.has_price_anchor) * 20 + v(f.has_urgency) * 10; break;
      case 'F4_visual':
        score = v(f.visual_quality_score) / 3 * 35 + v(f.product_visibility) / 3 * 30 + v(f.face_presence) / 2 * 20 + v(f.subtitle_presence) * 15; break;
      case 'F5_structure':
        score = v(f.stage_completeness) / 4 * 45 + v(f.v_text_consistency) / 3 * 30 + v(f.info_focus) / 2 * 25; break;
      default: score = null;
    }
    return score == null ? null : Math.max(0, Math.min(100, score));
  }

  function compare(op, actual, expected) {
    if (actual == null) { return false; }
    switch (op) {
      case '<=': return actual <= expected;
      case '<': return actual < expected;
      case '>=': return actual >= expected;
      case '>': return actual > expected;
      case '==': return actual === expected || actual == expected; // eslint-disable-line eqeqeq
      case '!=': return !(actual === expected || actual == expected); // eslint-disable-line eqeqeq
      default: return false;
    }
  }

  function matchTrigger(trigger, ctx) {
    if (!trigger) { return null; }
    var kind = trigger.kind;
    if (kind === 'always') { return { kind: 'always' }; }
    if (kind === 'all') {
      var hits = [];
      for (var i = 0; i < trigger.of.length; i++) {
        var h = matchTrigger(trigger.of[i], ctx);
        if (!h) { return null; }
        hits.push(h);
      }
      return { kind: 'all', hits: hits };
    }
    if (kind === 'any') {
      for (var j = 0; j < trigger.of.length; j++) {
        var hj = matchTrigger(trigger.of[j], ctx);
        if (hj) { return { kind: 'any', hit: hj }; }
      }
      return null;
    }
    if (kind === 'feature') {
      var fv = ctx.features[trigger.feature];
      if (isArr(trigger.value)) {
        if (trigger.op === 'in') { return trigger.value.indexOf(fv) >= 0 ? { kind: 'feature', feature: trigger.feature, value: fv } : null; }
        if (trigger.op === 'notIn') { return trigger.value.indexOf(fv) < 0 ? { kind: 'feature', feature: trigger.feature, value: fv } : null; }
        return null;
      }
      return compare(trigger.op, fv, trigger.value) ? { kind: 'feature', feature: trigger.feature, value: fv } : null;
    }
    if (kind === 'dim') {
      var dv = ctx.dims[trigger.dim];
      return compare(trigger.op, dv, trigger.value)
        ? { kind: 'dim', dim: trigger.dim, value: dv, gap: (50 - dv) } : null;
    }
    if (kind === 'factor') {
      var fev = factorScore(ctx, trigger.factor);
      return compare(trigger.op, fev, trigger.value)
        ? { kind: 'factor', factor: trigger.factor, value: fev } : null;
    }
    if (kind === 'archetype') {
      return trigger.in.indexOf(ctx.archetype) >= 0 ? { kind: 'archetype', value: ctx.archetype } : null;
    }
    if (kind === 'intent') {
      var okIntent = ctx.intent && (trigger.in.indexOf(ctx.intent) >= 0
        || (ctx.intentFamily && trigger.in.indexOf(ctx.intentFamily) >= 0));
      return okIntent ? { kind: 'intent', value: ctx.intent } : null;
    }
    if (kind === 'tier') {
      return trigger.in.indexOf(ctx.tierCode) >= 0 ? { kind: 'tier', value: ctx.tierCode } : null;
    }
    if (kind === 'flag') {
      return ctx.flags.indexOf(trigger.code) >= 0 ? { kind: 'flag', value: trigger.code } : null;
    }
    if (kind === 'missing') {
      var ind = ctx.indicators[trigger.indicator];
      var miss = !ind || ind.available === false;
      return miss ? { kind: 'missing', value: trigger.indicator } : null;
    }
    return null;
  }

  function matchApplies(applies, ctx) {
    if (!applies) { return true; }
    var as = applies.archetypes || ['*'];
    if (as.indexOf('*') < 0 && as.indexOf(ctx.archetype) < 0) { return false; }
    var intents = applies.intents || ['*'];
    if (intents.indexOf('*') >= 0) { return true; }
    if (!ctx.intent) { return false; }
    return intents.indexOf(ctx.intent) >= 0
      || (ctx.intentFamily && intents.indexOf(ctx.intentFamily) >= 0);
  }

  function priorityOf(item, ctx, hit) {
    var p = item.basePriority;
    if (ctx.tierCode === 'D' && p === 'P1') {
      var gap = hit && hit.kind === 'dim' && hit.value != null && hit.value < 40;
      if (gap) { p = 'P0'; }
    }
    if (ctx.tierCode === 'S' && p === 'P0') { p = 'P1'; }
    return p;
  }
  function relevanceOf(item, ctx, hit) {
    var r = 0;
    if (hit) {
      if (hit.kind === 'dim') { r += 50 + Math.max(0, 50 - (hit.value == null ? 50 : hit.value)); }
      if (hit.kind === 'all' && hit.hits) {
        hit.hits.forEach(function (h) {
          if (h.kind === 'dim') { r += 50 + Math.max(0, 50 - (h.value == null ? 50 : h.value)); }
          else { r += 20; }
        });
      }
      if (hit.kind === 'factor') { r += 45 + Math.max(0, 60 - (hit.value == null ? 60 : hit.value)); }
      if (hit.kind === 'feature') { r += 35; }
      if (hit.kind === 'archetype') { r += 25; }
      if (hit.kind === 'intent') { r += 25; }
      if (hit.kind === 'flag') { r += 20; }
      if (hit.kind === 'missing') { r += 15; }
    }
    if (item.applies && item.applies.archetypes && item.applies.archetypes.indexOf('*') < 0) { r += 10; }
    if (item.applies && item.applies.intents && item.applies.intents.indexOf('*') < 0) { r += 10; }
    return r;
  }

  function mapOut(src, ctx, priority, extra) {
    var gain = src.expectedGain || {};
    var dim = src.dimensionId || gain.dimension || '';
    var glossIds = (src.glossIds || []).slice();
    if (dim && DIM_GLOSS[dim] && glossIds.indexOf(DIM_GLOSS[dim]) < 0) { glossIds.unshift(DIM_GLOSS[dim]); }
    var stageGloss = 'stage_' + String(src.stage || '').toLowerCase();
    if (src.stage && src.stage !== 'VIS' && src.stage !== 'ALL' && glossIds.indexOf(stageGloss) < 0) { glossIds.push(stageGloss); }
    return {
      id: src.id,
      rank: 0,
      priority: priority,
      priorityLabel: PRIORITY_LABELS[priority] || priority,
      stage: src.stage,
      stageLabel: STAGE_LABELS[src.stage] || src.stage,
      category: src.category,
      dimensionId: dim,
      dimensionLabel: DIM_NAMES[dim] || '',
      title: src.title,
      issuePlain: src.issuePlain,
      issuePro: src.issuePro,
      evidence: { summary: src.evidenceHint || '', refs: src.evidenceRefs || [] },
      howTo: {
        window: (src.howTo && src.howTo.window) || '',
        visual: (src.howTo && src.howTo.visual) || '',
        script: (src.howTo && src.howTo.script) || ''
      },
      rewrite: { before: (src.rewrite && src.rewrite.before) || '', after: (src.rewrite && src.rewrite.after) || '' },
      why: { plain: src.whyPlain || '', pro: src.whyPro || '' },
      expectedGain: {
        low: gain.low == null ? null : gain.low,
        high: gain.high == null ? null : gain.high,
        unit: gain.unit || '分',
        dimension: dim,
        dimensionLabel: DIM_NAMES[dim] || '',
        confidence: gain.confidence || '低',
        basis: gain.basis || DEFAULT_GAIN_BASIS
      },
      applies: src.applies || { archetypes: ['*'], intents: ['*'] },
      reference: src.reference || null,
      effort: src.effort || '小',
      tags: (src.tags || []).slice(),
      glossIds: glossIds,
      source: 'library',
      matchedBy: extra && extra.matchedBy || 'trigger',
      addedAsFallback: !!(extra && extra.fallback)
    };
  }

  /**
   * 生成建议
   * @param {Object} analysis 见文件头（兼容两种形状）
   * @param {Object} opts {max=12, min=8, stages, excludeIds, dedupe=true,
   *                       archetype, intent, tier（可覆盖判断）}
   * @returns {Array} 建议数组（P0→P1→P2 已排序、已去重、≥min 条）
   */
  function buildAdvice(analysis, opts) {
    var o = opts || {};
    var ctx = analyze(analysis);
    if (o.archetype) { ctx.archetype = o.archetype; }
    if (o.intent) { ctx.intent = o.intent; ctx.intentFamily = (o.intent === 'B1' || o.intent === 'B2') ? 'B' : o.intent; }
    if (o.tier) { ctx.tierCode = o.tier; }
    var max = num(o.max) == null ? 12 : num(o.max);
    var min = num(o.min) == null ? 8 : num(o.min);
    if (min < 1) { min = 1; }
    if (max < min) { max = min; }
    var exclude = {};
    (o.excludeIds || []).forEach(function (id) { exclude[id] = 1; });
    var stageFilter = isArr(o.stages) && o.stages.length ? o.stages : null;

    var matched = [];
    items.forEach(function (it, idx) {
      if (it.fallback) { return; }
      if (exclude[it.id]) { return; }
      var hit = matchTrigger(it.trigger, ctx);
      if (!hit) { return; }
      if (!matchApplies(it.applies, ctx)) { return; }
      matched.push({ src: it, hit: hit, order: idx });
    });
    matched.sort(function (a, b) {
      var pa = PRIORITY_RANK[priorityOf(a.src, ctx, a.hit)];
      var pb = PRIORITY_RANK[priorityOf(b.src, ctx, b.hit)];
      if (pa !== pb) { return pa - pb; }
      var ra = relevanceOf(a.src, ctx, a.hit);
      var rb = relevanceOf(b.src, ctx, b.hit);
      if (ra !== rb) { return rb - ra; }
      return a.order - b.order;
    });

    var usedDedupe = {}, outSrc = [];
    if (o.dedupe === false) {
      outSrc = matched.slice();
    } else {
      matched.forEach(function (m) {
        var key = m.src.dedupeKey || m.src.id;
        if (usedDedupe[key]) { return; }
        usedDedupe[key] = 1;
        outSrc.push(m);
      });
    }
    if (stageFilter) {
      outSrc = outSrc.filter(function (m) { return stageFilter.indexOf(m.src.stage) >= 0; });
    }
    if (outSrc.length > max) { outSrc = outSrc.slice(0, max); }

    // 不足 min：从兜底池补足（按类别/意图匹配，优先 P1，其次 P2）
    if (outSrc.length < min) {
      var fbPool = fallbacks.filter(function (it) {
        if (exclude[it.id]) { return false; }
        if (stageFilter && stageFilter.indexOf(it.stage) < 0) { return false; }
        return matchApplies(it.applies, ctx);
      });
      fbPool.sort(function (a, b) { return PRIORITY_RANK[a.basePriority] - PRIORITY_RANK[b.basePriority]; });
      for (var i = 0; i < fbPool.length && outSrc.length < min; i++) {
        var fb = fbPool[i];
        var key = fb.dedupeKey || fb.id;
        if (usedDedupe[key]) { continue; }
        usedDedupe[key] = 1;
        outSrc.push({ src: fb, hit: { kind: 'fallback' }, order: 10000 + i, fallback: true });
      }
    }
    // 全局排序：优先级 → 相关性 → 顺序
    outSrc.sort(function (a, b) {
      var pa = PRIORITY_RANK[priorityOf(a.src, ctx, a.hit)];
      var pb = PRIORITY_RANK[priorityOf(b.src, ctx, b.hit)];
      if (pa !== pb) { return pa - pb; }
      var ra = relevanceOf(a.src, ctx, a.hit);
      var rb = relevanceOf(b.src, ctx, b.hit);
      if (ra !== rb) { return rb - ra; }
      return a.order - b.order;
    });
    if (outSrc.length > max) { outSrc = outSrc.slice(0, max); }

    var out = outSrc.map(function (m, i) {
      var p = priorityOf(m.src, ctx, m.hit);
      var mapped = mapOut(m.src, ctx, p, { fallback: !!m.fallback, matchedBy: m.hit && m.hit.kind });
      mapped.rank = i + 1;
      return mapped;
    });
    return out;
  }

  /* ------------------------------------------------------------------ 自检 */
  function allItems() { return items.concat(fallbacks); }
  function stats() {
    var byStage = {}, byCategory = {}, byPriority = {};
    allItems().forEach(function (it) {
      byStage[it.stage] = (byStage[it.stage] || 0) + 1;
      byCategory[it.category] = (byCategory[it.category] || 0) + 1;
      byPriority[it.basePriority] = (byPriority[it.basePriority] || 0) + 1;
    });
    return {
      total: allItems().length, triggerItems: items.length, fallbacks: fallbacks.length,
      byStage: byStage, byCategory: byCategory, byPriority: byPriority,
      withRewrite: allItems().filter(function (it) { return it.rewrite && it.rewrite.before && it.rewrite.after; }).length,
      withReference: allItems().filter(function (it) { return it.reference && it.reference.fid; }).length
    };
  }
  function validate() {
    var errors = [], warnings = [];
    var seen = {};
    allItems().forEach(function (it) {
      if (seen[it.id]) { errors.push('建议 id 重复：' + it.id); }
      seen[it.id] = 1;
      ['title', 'issuePlain', 'issuePro', 'whyPlain', 'whyPro'].forEach(function (k) {
        if (!it[k] || !String(it[k]).trim()) { errors.push(it.id + ' 缺少字段 ' + k); }
      });
      if (!it.howTo || !it.howTo.window || !it.howTo.visual || !it.howTo.script) { errors.push(it.id + ' howTo 不完整'); }
      if (!it.rewrite || !it.rewrite.before || !it.rewrite.after) { errors.push(it.id + ' rewrite 不完整'); }
      if (!it.expectedGain) { errors.push(it.id + ' 缺少 expectedGain'); }
      if (!it.reference || it.reference.fid == null) { errors.push(it.id + ' 缺少参考案例 fid'); }
      if (['S1', 'S2', 'S3', 'S4', 'VIS', 'ALL'].indexOf(it.stage) < 0) { errors.push(it.id + ' stage 非法：' + it.stage); }
      if (['P0', 'P1', 'P2'].indexOf(it.basePriority) < 0) { errors.push(it.id + ' basePriority 非法'); }
      if (!it.trigger) { errors.push(it.id + ' 缺少 trigger'); }
    });
    if (allItems().length < 60) { errors.push('建议库不足 60 条：' + allItems().length); }
    try {
      var fake = {
        class: { id: 'K1', intent_id: 'B1' },
        dei: { score: 55.81, tier: 'A', coverage: 1 },
        dimensions: [{ id: 'D-A', score: 71.2 }, { id: 'D-B', score: 40.53 }, { id: 'D-C', score: 42.34 }, { id: 'D-D', score: 64.06 }],
        features: { text: { proof_strength: 2, mechanism_strength: 3, hook_strength: 3 }, visual: { visual_quality_score: 3 } }
      };
      var arr = buildAdvice(fake, { min: 8, max: 12 });
      if (!arr || arr.length < 8) { errors.push('buildAdvice 冒烟测试不足 8 条：' + (arr ? arr.length : 0)); }
      var ranks = arr.map(function (x) { return PRIORITY_RANK[x.priority]; });
      for (var i = 1; i < ranks.length; i++) { if (ranks[i] < ranks[i - 1]) { errors.push('buildAdvice 排序错误'); break; } }
      var ids = {}; arr.forEach(function (x) { if (ids[x.id]) { errors.push('buildAdvice 输出重复：' + x.id); } ids[x.id] = 1; });
      var fields = ['id', 'priority', 'stage', 'title', 'issuePlain', 'issuePro', 'howTo', 'rewrite', 'why', 'expectedGain', 'reference'];
      arr.forEach(function (x) {
        fields.forEach(function (f) { if (x[f] == null) { errors.push('输出缺字段 ' + f + '（建议 ' + x.id + '）'); } });
      });
    } catch (e) {
      errors.push('buildAdvice 冒烟测试抛错：' + e.message);
    }
    return {
      ok: errors.length === 0, errors: errors, warnings: warnings,
      stats: stats(), version: VERSION
    };
  }

  var ADVICE = {
    version: VERSION,
    modelVersion: MODEL_VERSION,
    updatedAt: UPDATED_AT,
    stages: STAGE_LABELS,
    priorities: PRIORITY_LABELS,
    items: items,
    fallbacks: fallbacks,
    get: function (id) {
      var found = null;
      allItems().forEach(function (it) { if (it.id === id) { found = it; } });
      return found;
    },
    list: function (filter) {
      var f = filter || {};
      return allItems().filter(function (it) {
        if (f.stage && it.stage !== f.stage) { return false; }
        if (f.category && it.category !== f.category) { return false; }
        if (f.priority && it.basePriority !== f.priority) { return false; }
        if (f.fallback === false && it.fallback) { return false; }
        if (f.fallback === true && !it.fallback) { return false; }
        return true;
      });
    },
    buildAdvice: buildAdvice,
    analyze: analyze,
    stats: stats,
    validate: validate
  };
  return ADVICE;
});
