/* =============================================================================
   LIVEFLOW Quant Studio · content/script_copy.js
   脚本文案库（Round4 v1.0.0）· 供 product-script 引擎 / 前端脚本工作台 / AI narrate 使用
   -----------------------------------------------------------------------------
   内容：≥80 条「口播台词 + 字幕重点」短句，按
     阶段 S1 钩子 / S2 产品介绍 / S2 证明 / S3 机制 / S4 进房引导
     × 内容形态 K1–K6 × 底妆品类（foundation/cushion/powder/primer/concealer）
     × 场景（直播中 live_now / 预告 upcoming / 未定 undecided）
     × 约束（无素材 no_material / 不露脸 no_face / 活动未确认 activity_unconfirmed / 只有手机 phone_only / 只有产品 product_only）
   每条：id / stage / role / 适用类别/意图/目标/品类/场景/约束 / text（可直接念）/ subtitle（≤12 字）/
        condition（适用条件）/ complianceTags / tone。
   另含：categoryLabels / painLabels / sellingPointLabels / proofLabels（与 product-data 枚举 id 对齐）、
        subtitleLibrary（20 条字幕重点）、safeFallbacks（约束替代方案）、
        pick()/hookLine()/ctaLine()/fill()/stats()/validate()/toJSON()。
   合规：默认 activityConfirmed=false，价格/赠品/数字一律用"以直播间为准"占位；
        COMPLIANCE.checkText(text) 可校验单条；needs_confirm 条目在活动确认后才能填数字。
   导出：window.SCRIPT_COPY（node require 兼容）。
   ========================================================================== */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  root.SCRIPT_COPY = api;
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
})(typeof window !== 'undefined' ? window : globalThis, function (root) {
  'use strict';

  var VERSION = '1.0.0';
  var UPDATED_AT = '2026-11-06';

  var STAGES = { S1: '钩子（0–3s）', S2: '产品介绍 / 证明', S3: '权益机制', S4: '进房引导' };
  var ROLES = { hook: '钩子', product: '产品介绍', proof: '证明', mechanism: '机制', cta: '进房引导' };
  var GOALS = { live: '进直播间', cart: '挂车', upcoming: '直播预告' };
  var LIVE_STATUS = { live_now: '直播中', upcoming: '预告', undecided: '未定' };

  var categoryLabels = { foundation: '粉底液', cushion: '气垫', powder: '散粉', primer: '妆前', concealer: '遮瑕' };
  var painLabels = {
    pain_flakey: '下午卡粉斑驳', pain_oil_shine: '出油脱妆', pain_cakey: '假面厚重', pain_shade_wrong: '色号假白',
    pain_oxidize: '暗沉', pain_cover_poor: '痘印遮不住', pain_breakout: '闷痘敏感', pain_dry: '干燥起皮',
    pain_refill_cakey: '补妆卡粉', pain_short_wear: '持妆不够', pain_low_cover: '遮瑕不够', pain_uneven: '色号不均',
    pain_patchy: '补妆斑驳', pain_oil_back: '很快出油', pain_cakey_finish: '卡粉浮粉', pain_heavy: '妆感重',
    pain_flashback: '假白反光', pain_pilling: '搓泥', pain_breakout_primer: '闷痘', pain_short_wear_primer: '持妆不持久',
    pain_white_cast: '假白', pain_not_cover: '遮不住', pain_creases: '卡纹', pain_dry_crack: '干裂',
    pain_shade_off: '色号突兀', pain_oxidize_dark: '暗沉'
  };
  var sellingPointLabels = {
    long_wear: '持妆', oil_control: '控油', lightweight: '轻薄', high_coverage: '高遮瑕', hydrating: '滋润养肤',
    glow: '水光提亮', shade_fit: '色号适配', pore_blur: '隐形毛孔', sweatproof: '防水抗汗', comfort: '不闷痘',
    value: '性价比', convenience: '便携补妆', beginner_friendly: '新手友好', sensitive_friendly: '敏感肌友好',
    natural_finish: '自然裸妆', matte_finish: '柔雾哑光'
  };
  var proofLabels = {
    half_face: '半脸对比', wear_test: '持妆实测', hand_swatch: '手部试色', texture: '质地展示',
    ingredient: '成分说明', number: '参数数字', sweat: '防水测试', shade_demo: '色号演示',
    oil_test: '油皮实测', dry_test: '干皮实测', sensitive_test: '敏感肌试用', compare: '同类对比'
  };

  /* ======================================================================
     台词库（stage/role/适用条件 + 台词 + 字幕 + 合规标签）
     约定：
       - 数组中 '*' 表示不限；查询时缺失维度只匹配 '*'；
       - complianceTags：
           safe           无功效/价格承诺，可直接用
           needs_confirm  含活动/价格/赠品/时间，需活动确认后填数字（默认不填）
           no_number      不含数字，活动未确认也能用
           needs_evidence 功效/测试类表述，需要真实素材或参数支撑
           no_face_ok     不露脸可拍
           no_material_ok 无素材可用的替代写法
       - text 中的 {product}/{pain}/{price}/{gift}/{time} 等占位由 fill()/引擎填入。
     ====================================================================== */
  var LINES = [
    /* ------------------------------------------------------- S1 钩子（16） */
    { id: 'S1-01', stage: 'S1', role: 'hook', archetypes: ['K2'], intents: ['*'], goals: ['*'], categories: ['foundation'], scenes: ['*'], constraints: ['*'],
      text: '下午卡粉斑驳的姐妹先别划走——我拿这瓶做了半边脸 8 小时实测。', subtitle: '卡粉斑驳看这条',
      condition: '品类=粉底液，人群痛点=卡粉斑驳；需有对比素材', complianceTags: ['safe', 'needs_evidence'], tone: '亲切直接' },
    { id: 'S1-02', stage: 'S1', role: 'hook', archetypes: ['K2'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '油皮下午脱妆的，这条按你的肤质讲。', subtitle: '油皮看这条',
      condition: '人群=油皮；任何底妆品类', complianceTags: ['safe'], tone: '亲切' },
    { id: 'S1-03', stage: 'S1', role: 'hook', archetypes: ['K2'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '同一光线，左边素颜、右边上完——先看差别，再决定要不要听我讲。', subtitle: '半边脸对比',
      condition: '有半脸对比素材；适合效果证明型', complianceTags: ['safe', 'needs_evidence'], tone: '自信' },
    { id: 'S1-04', stage: 'S1', role: 'hook', archetypes: ['K1'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '先别急着买——今天直播间的机制我放最后说，先看效果。', subtitle: '先看效果再听机制',
      condition: '机制型内容；活动未确认也可用（不写数字）', complianceTags: ['safe', 'no_number'], tone: '稳重' },
    { id: 'S1-05', stage: 'S1', role: 'hook', archetypes: ['K1'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '今天直播间有安排，但具体价格和赠品以直播间为准——我先讲产品。', subtitle: '机制以直播间为准',
      condition: '活动未确认；用"以直播间为准"占位', complianceTags: ['needs_confirm', 'no_number'], tone: '诚实' },
    { id: 'S1-06', stage: 'S1', role: 'hook', archetypes: ['K3'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '手残党 30 秒学会：三步搞定不卡粉底妆，最后一步在直播间教你选色。', subtitle: '手残党 30 秒学会',
      condition: '教程型；有真人出镜更佳', complianceTags: ['safe'], tone: '教学' },
    { id: 'S1-07', stage: 'S1', role: 'hook', archetypes: ['K3'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '别再瞎涂粉底了——正确顺序其实是这三步。', subtitle: '三步正确顺序',
      condition: '教程型；适合新手人群', complianceTags: ['safe'], tone: '纠错' },
    { id: 'S1-08', stage: 'S1', role: 'hook', archetypes: ['K4'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '相亲前 10 分钟，我把半边脸毁了……然后又救回来了。', subtitle: '10 分钟救回来了',
      condition: '剧情/反差型；有前后对比更佳', complianceTags: ['safe'], tone: '剧情' },
    { id: 'S1-09', stage: 'S1', role: 'hook', archetypes: ['K4'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '同样带妆 8 小时，为什么别人像刚上妆、我却斑驳？', subtitle: '同样 8 小时差在哪',
      condition: '悬念型；需有 8 小时实拍素材', complianceTags: ['safe', 'needs_evidence'], tone: '悬念' },
    { id: 'S1-10', stage: 'S1', role: 'hook', archetypes: ['K5'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '这瓶粉底我用空两瓶了，今天说点真心话。', subtitle: '用空两瓶的真心话',
      condition: '真人种草；需真实自用（不可虚构）', complianceTags: ['safe'], tone: '真诚' },
    { id: 'S1-11', stage: 'S1', role: 'hook', archetypes: ['K5'], intents: ['*'], goals: ['*'], categories: ['foundation'], scenes: ['*'], constraints: ['*'],
      text: '我妈我妹都在用的粉底，今天给你看 8 小时后的鼻翼。', subtitle: '看 8 小时后鼻翼',
      condition: '真人种草；家人使用需真实', complianceTags: ['safe', 'needs_evidence'], tone: '亲近' },
    { id: 'S1-12', stage: 'S1', role: 'hook', archetypes: ['K6'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '（无口播）字幕：黄黑皮/油皮看这条 → 8 小时后实拍。', subtitle: '黄黑皮油皮看这条',
      condition: '无口播纯画面；需字幕后置', complianceTags: ['safe', 'no_face_ok'], tone: '字幕' },
    { id: 'S1-13', stage: 'S1', role: 'hook', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['no_face'],
      text: '不出脸也能说清楚：只拍手和产品，三个角度看出质地。', subtitle: '不露脸也能拍',
      condition: '约束=不露脸；手部/产品特写', complianceTags: ['safe', 'no_face_ok'], tone: '安心' },
    { id: 'S1-14', stage: 'S1', role: 'hook', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['no_material'],
      text: '手头没有实拍素材？先看这张对比卡，再教你怎么补拍。', subtitle: '没素材先看这张',
      condition: '约束=无素材；用旧素材/官方图+字幕', complianceTags: ['safe', 'no_material_ok'], tone: '实用' },
    { id: 'S1-15', stage: 'S1', role: 'hook', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['phone_only'],
      text: '一部手机就能拍：窗边自然光 + 桌面三个机位。', subtitle: '一部手机就能拍',
      condition: '约束=只有手机；自然光/桌面', complianceTags: ['safe', 'no_material_ok'], tone: '接地气' },
    { id: 'S1-16', stage: 'S1', role: 'hook', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '底妆下午就斑驳的姐妹，这条看完再决定买不买。', subtitle: '看完再决定买不买',
      condition: '通用钩子；任何底妆痛点', complianceTags: ['safe'], tone: '朋友式' },

    /* --------------------------------------------- S2 产品介绍（14） */
    { id: 'S2-01', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['foundation'], scenes: ['*'], constraints: ['*'],
      text: '先看质地：挤一泵在手背推开，延展性不错，不会一坨糊住。', subtitle: '先看质地',
      condition: '粉底液；需质地特写', complianceTags: ['safe'], tone: '展示' },
    { id: 'S2-02', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['foundation'], scenes: ['*'], constraints: ['*'],
      text: '它主打持妆和遮瑕，但这两点我不口头说，下面直接给你看 8 小时。', subtitle: '持妆遮瑕看实测',
      condition: '粉底液；有 8 小时素材', complianceTags: ['safe', 'needs_evidence'], tone: '自信' },
    { id: 'S2-03', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['foundation'], scenes: ['*'], constraints: ['*'],
      text: '色号我按肤色分：白皮看 01，自然色看 02，黄调看 03——不确定的在直播间帮你选。', subtitle: '按肤色选色号',
      condition: '粉底液；有 3 个色号', complianceTags: ['safe'], tone: '贴心' },
    { id: 'S2-04', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['cushion'], scenes: ['*'], constraints: ['*'],
      text: '气垫先看粉扑取粉：按一下够半张脸，不会一次蘸太多。', subtitle: '气垫先看取粉',
      condition: '气垫；需粉扑取粉特写', complianceTags: ['safe'], tone: '展示' },
    { id: 'S2-05', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['cushion'], scenes: ['*'], constraints: ['*'],
      text: '补妆前先用纸巾按掉油，再拍气垫，卡粉会少很多。', subtitle: '补妆前先按油',
      condition: '气垫；补妆场景', complianceTags: ['safe'], tone: '实用' },
    { id: 'S2-06', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['powder'], scenes: ['*'], constraints: ['*'],
      text: '散粉先看粉质：手指搓开是细的，上脸不会一块白。', subtitle: '散粉看粉质',
      condition: '散粉；需粉质特写', complianceTags: ['safe'], tone: '展示' },
    { id: 'S2-07', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['powder'], scenes: ['*'], constraints: ['*'],
      text: '定妆只按 T 区和眼下，别全脸扫，容易浮粉。', subtitle: '定妆只按 T 区',
      condition: '散粉；定妆教学', complianceTags: ['safe'], tone: '教学' },
    { id: 'S2-08', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['primer'], scenes: ['*'], constraints: ['*'],
      text: '妆前先在手背试：推开是水感还是硅感，决定你后面搓不搓泥。', subtitle: '妆前先看质地',
      condition: '妆前；手背试质地', complianceTags: ['safe'], tone: '教学' },
    { id: 'S2-09', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['primer'], scenes: ['*'], constraints: ['*'],
      text: '妆前别涂太厚，黄豆大小就够，等 30 秒再上粉底。', subtitle: '妆前黄豆大小',
      condition: '妆前；用量教学', complianceTags: ['safe'], tone: '教学' },
    { id: 'S2-10', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['concealer'], scenes: ['*'], constraints: ['*'],
      text: '遮瑕先点泪沟和痘印，用指腹温度按开，别来回蹭。', subtitle: '遮瑕点按别蹭',
      condition: '遮瑕；有泪沟/痘印演示', complianceTags: ['safe'], tone: '教学' },
    { id: 'S2-11', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['concealer'], scenes: ['*'], constraints: ['*'],
      text: '遮瑕色号要比粉底浅半号，才提亮不突兀。', subtitle: '遮瑕浅半号',
      condition: '遮瑕；有色号体系', complianceTags: ['safe'], tone: '教学' },
    { id: 'S2-12', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '成分表我放这（画面），主打保湿和服帖，具体以包装为准。', subtitle: '成分以包装为准',
      condition: '有成分表包装；不得编造成分', complianceTags: ['safe', 'needs_evidence'], tone: '严谨' },
    { id: 'S2-13', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '质地展示：推开、拍开、成膜三步，你看它每一步的状态。', subtitle: '推开拍开成膜',
      condition: '有质地演示素材', complianceTags: ['safe'], tone: '展示' },
    { id: 'S2-14', stage: 'S2', role: 'product', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['product_only'],
      text: '只有产品也能拍：三脚架固定，拍质地、包装、上手三个特写。', subtitle: '只有产品也能拍',
      condition: '约束=只有产品；三脚架/桌面', complianceTags: ['safe', 'no_material_ok'], tone: '实用' }
,

    /* ------------------------------------------------ S2 证明（22 条） */
    { id: 'S2-15', stage: 'S2', role: 'proof', archetypes: ['K2'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '同一光线，左边素颜、右边上完——你自己看暗沉和毛孔差别。', subtitle: '半边脸对比',
      condition: '有半脸对比素材；同光线同角度', complianceTags: ['safe', 'needs_evidence'], tone: '自信' },
    { id: 'S2-16', stage: 'S2', role: 'proof', archetypes: ['K2'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '现在是早上 8 点，等到下午 4 点我再看一次鼻翼和嘴角。', subtitle: '8 小时实拍开始',
      condition: '持妆实测；需真实计时', complianceTags: ['safe', 'needs_evidence'], tone: '记录' },
    { id: 'S2-17', stage: 'S2', role: 'proof', archetypes: ['K2'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '8 小时后：鼻翼有一点出油，但没斑驳，整体还在。', subtitle: '8 小时后实拍',
      condition: '持妆实测结果；按真实情况说', complianceTags: ['safe', 'needs_evidence'], tone: '真实' },
    { id: 'S2-18', stage: 'S2', role: 'proof', archetypes: ['K2'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '喷水测试：喷完用纸巾按，看它掉不掉色。', subtitle: '喷水测试',
      condition: '防水测试；需真实素材', complianceTags: ['safe', 'needs_evidence'], tone: '测试' },
    { id: 'S2-19', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '成分亮点我只说两个：保湿的、成膜的，其他看成分表。', subtitle: '成分看这张表',
      condition: '有成分表包装；不编造成分', complianceTags: ['safe', 'needs_evidence'], tone: '严谨' },
    { id: 'S2-20', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '官方参数写的是持妆 8 小时——我按 8 小时实拍给你看。', subtitle: '按 8 小时实拍',
      condition: '有官方参数 + 实测素材', complianceTags: ['needs_evidence'], tone: '对照' },
    { id: 'S2-21', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '左边是普通粉底、右边是它，同一天同一光线。', subtitle: '同天同光线对比',
      condition: '有同类对比素材；不做贬低性表述', complianceTags: ['needs_evidence'], tone: '客观' },
    { id: 'S2-22', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '三个色号手臂试色：01 白皮、02 自然色、03 黄调。', subtitle: '三色号试色',
      condition: '有色号体系；手臂试色素材', complianceTags: ['safe'], tone: '展示' },
    { id: 'S2-23', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '挤出来是这种流动性，推开不搓泥，叠两层也不厚。', subtitle: '质地流动性',
      condition: '有质地演示；"不搓泥"需真实体验', complianceTags: ['safe', 'needs_evidence'], tone: '展示' },
    { id: 'S2-24', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '油皮实测：T 区 4 小时出油后，用纸巾按一下没掉妆。', subtitle: '油皮 4 小时实测',
      condition: '油皮实测；需真实素材', complianceTags: ['needs_evidence'], tone: '实测' },
    { id: 'S2-25', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '干皮实测：鼻翼和法令纹没卡粉，前提是妆前做好保湿。', subtitle: '干皮没卡粉',
      condition: '干皮实测；说明前提条件', complianceTags: ['needs_evidence'], tone: '实测' },
    { id: 'S2-26', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '敏感肌先别全脸——耳后或下颌线试 24 小时。', subtitle: '敏感肌先局部试',
      condition: '敏感肌建议；不得承诺零刺激', complianceTags: ['safe'], tone: '谨慎' },
    { id: 'S2-27', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '闷不闷痘因人而异，建议先小面积试用。', subtitle: '先小面积试用',
      condition: '痘肌顾虑；不做绝对承诺', complianceTags: ['safe'], tone: '谨慎' },
    { id: 'S2-28', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['no_material'],
      text: '没有实拍对比？用两张同角度照片也行，标注拍摄时间。', subtitle: '没对比用同角度照片',
      condition: '约束=无素材；旧图/官方图标注来源', complianceTags: ['safe', 'no_material_ok'], tone: '实用' },
    { id: 'S2-29', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['no_material'],
      text: '没有测试视频？拍一段 10 秒上手试色，也比纯口播强。', subtitle: '10 秒试色也行',
      condition: '约束=无素材；用短试色替代', complianceTags: ['safe', 'no_material_ok'], tone: '实用' },
    { id: 'S2-30', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['phone_only'],
      text: '手机拍细节：靠近产品 20cm，手动对焦，别开美颜。', subtitle: '原相机拍细节',
      condition: '约束=只有手机', complianceTags: ['safe'], tone: '教学' },
    { id: 'S2-31', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['product_only'],
      text: '只有产品：拍包装正面、背面成分、质地三连拍，配字幕说明。', subtitle: '包装成分质地',
      condition: '约束=只有产品', complianceTags: ['safe', 'no_material_ok'], tone: '实用' },
    { id: 'S2-32', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '我不说"绝了"，直接给你看：上脸、拍开、8 小时后。', subtitle: '不吹不黑看实拍',
      condition: '通用证明；需素材', complianceTags: ['safe', 'needs_evidence'], tone: '实在' },
    { id: 'S2-33', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '这个成分解决的是服帖问题，不是美白——别被别的宣传带偏。', subtitle: '成分只讲服帖',
      condition: '成分说明；不宣称美白（无特证时）', complianceTags: ['needs_evidence'], tone: '严谨' },
    { id: 'S2-34', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '遮瑕看这里：痘印上点两下，边缘按开，不厚重。', subtitle: '痘印点按遮瑕',
      condition: '遮瑕演示；有痘印素材', complianceTags: ['safe'], tone: '教学' },
    { id: 'S2-35', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '自然光下看妆效：不是假面白，是接近自己肤色。', subtitle: '自然光看妆效',
      condition: '自然光拍摄；避免"假白"表述', complianceTags: ['needs_evidence'], tone: '客观' },
    { id: 'S2-36', stage: 'S2', role: 'proof', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '如果你也没有对比素材，就拍"上妆过程 + 完成效果"，一样能证明。', subtitle: '过程+效果也能证',
      condition: '约束=无素材；过程+结果替代', complianceTags: ['safe', 'no_material_ok'], tone: '实用' },

    /* ---------------------------------------------- S3 权益机制（16 条） */
    { id: 'S3-01', stage: 'S3', role: 'mechanism', archetypes: ['K1'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '价格和赠品以直播间为准，先点关注别错过。', subtitle: '以直播间为准',
      condition: '活动未确认；用占位', complianceTags: ['needs_confirm', 'no_number'], tone: '诚实' },
    { id: 'S3-02', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '今天的赠品以直播间为准，我不在这里写数字。', subtitle: '赠品以直播间为准',
      condition: '活动未确认', complianceTags: ['needs_confirm', 'no_number'], tone: '诚实' },
    { id: 'S3-03', stage: 'S3', role: 'mechanism', archetypes: ['K1'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '套装内容以直播间为准，先看产品本身。', subtitle: '套装以直播间为准',
      condition: '活动未确认', complianceTags: ['needs_confirm', 'no_number'], tone: '稳重' },
    { id: 'S3-04', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '有没有替换装、送不送，进直播间问一句最清楚。', subtitle: '进直播间问替换装',
      condition: '活动未确认；不写件数', complianceTags: ['safe', 'no_number'], tone: '实用' },
    { id: 'S3-05', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '试用装机制以直播间为准，敏感肌建议先试。', subtitle: '试用装以直播间为准',
      condition: '活动未确认；敏感肌提醒', complianceTags: ['needs_confirm', 'no_number'], tone: '贴心' },
    { id: 'S3-06', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '运费险和退换规则以直播间和商品页为准。', subtitle: '退换看页面规则',
      condition: '不得承诺平台规则外退货', complianceTags: ['safe'], tone: '严谨' },
    { id: 'S3-07', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '退换保障按平台规则来，先看清规则再拍。', subtitle: '先看规则再拍',
      condition: '不得夸大保障', complianceTags: ['safe'], tone: '严谨' },
    { id: 'S3-08', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '直播间专属的机制，我只在直播里讲，视频里不写死。', subtitle: '专属机制直播间讲',
      condition: '活动未确认；制造合理期待', complianceTags: ['safe', 'no_number'], tone: '神秘' },
    { id: 'S3-09', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '限不限量以直播间为准，这场有安排。', subtitle: '限量以直播间为准',
      condition: '活动未确认；不做虚假稀缺', complianceTags: ['needs_confirm', 'no_number'], tone: '稳重' },
    { id: 'S3-10', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '会员权益以直播间为准，先关注不亏。', subtitle: '会员权益进直播间',
      condition: '活动未确认', complianceTags: ['safe', 'no_number'], tone: '轻松' },
    { id: 'S3-11', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '今天直播间到手价 {price}，和平时 {anchor} 对比，具体以直播间为准。', subtitle: '到手价以直播间为准',
      condition: '活动已确认，price/anchor 字段由引擎填入', complianceTags: ['needs_confirm'], tone: '促销' },
    { id: 'S3-12', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '拍下送 {gift}，件数和规则以直播间为准。', subtitle: '赠品以直播间为准',
      condition: '活动已确认，gift 字段由引擎填入', complianceTags: ['needs_confirm'], tone: '促销' },
    { id: 'S3-13', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '这次活动具体机制还没定，我先讲产品，定了在直播间说。', subtitle: '活动未定',
      condition: '活动未确认；用安全写法', complianceTags: ['safe', 'no_number'], tone: '诚实' },
    { id: 'S3-14', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '值不值看用量：一瓶能用 {months} 个月，算下来每天几块钱。', subtitle: '算下来每天几块',
      condition: '需真实用量测算；months 由引擎填入', complianceTags: ['needs_confirm'], tone: '算账' },
    { id: 'S3-15', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '为什么现在买：一是有活动、二是有赠品，具体以直播间为准。', subtitle: '现在买的理由',
      condition: '活动未确认；不写数字', complianceTags: ['needs_confirm', 'no_number'], tone: '直接' },
    { id: 'S3-16', stage: 'S3', role: 'mechanism', archetypes: ['*'], intents: ['*'], goals: ['*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '不急着拍也行——先进直播间听我讲完机制再决定。', subtitle: '听完机制再决定',
      condition: '降低决策压力；通用', complianceTags: ['safe'], tone: '松弛' },

    /* ---------------------------------------------- S4 进房引导（16 条） */
    { id: 'S4-01', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['live', '*'], categories: ['*'], scenes: ['live_now'], constraints: ['*'],
      text: '现在点左下角进直播间，报视频有专属安排，我在里面等你。', subtitle: '点进直播间',
      condition: '直播中；不写具体赠品', complianceTags: ['safe', 'no_number'], tone: '直接' },
    { id: 'S4-02', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['live', '*'], categories: ['*'], scenes: ['live_now'], constraints: ['*'],
      text: '正在直播，点进直播间，我按你的肤质帮你选色号。', subtitle: '按肤质帮你选',
      condition: '直播中；选色承接', complianceTags: ['safe'], tone: '贴心' },
    { id: 'S4-03', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['live', '*'], categories: ['*'], scenes: ['live_now'], constraints: ['*'],
      text: '别在视频里下单，进直播间报视频，机制不一样。', subtitle: '进直播间报视频',
      condition: '直播中；价格/机制需活动确认', complianceTags: ['needs_confirm'], tone: '直接' },
    { id: 'S4-04', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['upcoming', '*'], categories: ['*'], scenes: ['upcoming'], constraints: ['*'],
      text: '今晚 8 点开播，点关注+预约，开播第一时间提醒你。', subtitle: '点预约不迷路',
      condition: '预告；开播时间由引擎填（此处示例）', complianceTags: ['needs_confirm'], tone: '明确' },
    { id: 'S4-05', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['upcoming', '*'], categories: ['*'], scenes: ['upcoming'], constraints: ['*'],
      text: '明天同一时间直播，先点预约，开播我讲怎么选。', subtitle: '先点预约',
      condition: '预告；时间以实际为准', complianceTags: ['needs_confirm'], tone: '明确' },
    { id: 'S4-06', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['upcoming', '*'], categories: ['*'], scenes: ['upcoming'], constraints: ['*'],
      text: '预告一下：这周有直播专场，点预约不迷路。', subtitle: '这周直播专场',
      condition: '预告；时间未精确时用', complianceTags: ['safe'], tone: '预告' },
    { id: 'S4-07', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['upcoming', '*'], categories: ['*'], scenes: ['undecided'], constraints: ['*'],
      text: '直播时间还没定，先点关注，定了我发视频说。', subtitle: '点关注等通知',
      condition: '直播未定；安全写法', complianceTags: ['safe'], tone: '诚实' },
    { id: 'S4-08', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['upcoming', '*'], categories: ['*'], scenes: ['undecided'], constraints: ['*'],
      text: '不确定什么时候播？先关注，开播你会收到提醒。', subtitle: '先关注等开播',
      condition: '直播未定；安全写法', complianceTags: ['safe'], tone: '友好' },
    { id: 'S4-09', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['live', '*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '想让我帮你选色号的，进直播间说一句你的肤色。', subtitle: '说肤色帮你选',
      condition: '选色承接；通用', complianceTags: ['safe'], tone: '贴心' },
    { id: 'S4-10', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['B1', 'B'], goals: ['cart', '*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '想直接拍的点左下角小黄车；想听讲解的，进直播间。', subtitle: '小黄车或进直播间',
      condition: '挂车意图；保留进房路径', complianceTags: ['safe'], tone: '二选一' },
    { id: 'S4-11', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['B2', 'B'], goals: ['cart', '*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '搜不到？直接点进直播间，我把方法说清楚。', subtitle: '直接进直播间',
      condition: '搜索/橱窗意图；缩短路径', complianceTags: ['safe'], tone: '解决' },
    { id: 'S4-12', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['live', '*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '视频里只讲产品，专属机制和选色在直播间。', subtitle: '专属机制直播间',
      condition: '活动未确认；不写数字', complianceTags: ['safe', 'no_number'], tone: '引导' },
    { id: 'S4-13', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['live', '*'], categories: ['*'], scenes: ['live_now'], constraints: ['*'],
      text: '这场讲完就下播，想听的早点进来。', subtitle: '讲完就下播',
      condition: '直播中；不得虚构具体时间', complianceTags: ['safe', 'no_number'], tone: '紧迫' },
    { id: 'S4-14', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['live', '*'], categories: ['*'], scenes: ['*'], constraints: ['no_face'],
      text: '不出镜也能帮你选：进直播间发肤色，我打字回你。', subtitle: '发肤色打字回你',
      condition: '约束=不露脸；直播承接', complianceTags: ['safe', 'no_face_ok'], tone: '安心' },
    { id: 'S4-15', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['live', '*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '评论区说你的肤质，我直播时一个个讲。', subtitle: '评论区说肤质',
      condition: '轻互动；作为进房补充', complianceTags: ['safe'], tone: '互动' },
    { id: 'S4-16', stage: 'S4', role: 'cta', archetypes: ['*'], intents: ['A', '*'], goals: ['live', '*'], categories: ['*'], scenes: ['*'], constraints: ['*'],
      text: '先点关注，直播开始你就能看到我。', subtitle: '点关注不迷路',
      condition: '通用收尾；直播未定也可用', complianceTags: ['safe'], tone: '温和' }
  ];

  /* ======================================================================
     扩展字段（可空，Round4 数据对齐）：每条台词自动补
       proofHint  证明方式/拍摄提示（前端可折叠展示）
       guard      合规注意（内部校验/运营提示，不对客户展示）
     来源对齐 product_library.selling_point_details[].proof/guard、material_details[].how、
     script_reference.compliance_blacklist.replacements；手写值优先（line 上已有则保留）。
     ====================================================================== */
  var PROOF_HINT_BY_ROLE = {
    hook: '首帧给结果/冲突画面（对比、实测结果、产品特写+大字），不要空镜或logo开场。',
    product: '产品特写/质地展示：挤出、推开、包装正面，画面与口播卖点同步。',
    proof: '需要可核对素材：上脸/半脸对比/持妆计时/试色/成分表/参数数字；同光线同角度。',
    mechanism: '拍价格/赠品/时间贴片（活动确认后），或口头说明「以直播间为准」；与直播间实际一致。',
    cta: '收尾画面加直播间入口贴片/箭头+时间字幕（预告时）；口播给明确进房动作。'
  };
  var PROOF_HINT_BY_CONSTRAINT = {
    no_material: '无素材替代：产品特写+字幕说明，或官方图/旧图做对比卡并标注来源。',
    no_face: '不露脸替代：手部操作特写+产品/场景+大字字幕。',
    phone_only: '手机拍摄：窗边自然光、产品 20cm 手动对焦、别开美颜。',
    product_only: '只有产品：包装正面/背面成分/质地三连拍，配字幕说明。'
  };
  var GUARD_BY_TAG = {
    needs_confirm: '活动未确认时不得写价格/赠品/时间/件数数字，统一「以直播间为准」；确认后也必须与直播间一致。',
    no_number: '本条不含数字，活动未确认可直接用。',
    needs_evidence: '涉及效果/测试表述需真实素材或官方参数支撑，禁止编造数据。',
    no_face_ok: '确保镜头不要求露脸。',
    no_material_ok: '无素材时按替代方案拍摄，不硬凑画面。'
  };
  var GUARD_BY_ROLE = {
    mechanism: '机制必须与直播间实际一致，禁止虚构原价/赠品。',
    cta: '不承诺成交/效果，引导到平台内直播间。',
    proof: '效果类表述需可核对素材。'
  };
  function deriveProofHint(line) {
    if (line.proofHint) { return line.proofHint; }
    var base = PROOF_HINT_BY_ROLE[line.role] || '按该段目的准备对应画面证据。';
    var cons = (line.constraints || []).filter(function (c) { return c !== '*'; });
    if (cons.length && PROOF_HINT_BY_CONSTRAINT[cons[0]]) { base = PROOF_HINT_BY_CONSTRAINT[cons[0]] + ' ' + base; }
    if ((line.complianceTags || []).indexOf('needs_evidence') >= 0) { base += '（需真实素材/参数支撑，不可编造）'; }
    return base;
  }
  function deriveGuard(line) {
    if (line.guard) { return line.guard; }
    var parts = [];
    (line.complianceTags || []).forEach(function (t) { if (GUARD_BY_TAG[t]) { parts.push(GUARD_BY_TAG[t]); } });
    if (GUARD_BY_ROLE[line.role]) { parts.push(GUARD_BY_ROLE[line.role]); }
    if (!parts.length) { parts.push('常规文案，按平台规则发布。'); }
    return '内部提示（不对客户展示）：' + parts.join('');
  }
  /* ---- 对齐 product-data script_reference.json.hint_fields（单一事实源，只增不改） ----
     proof_hint_enum 13 类（id/label/material_types/source_pattern）
     guard_categories 8 类（id/label/example）
     每条台词输出：
       proofHintId    proof_hint_enum 分类 id（客户可见文案仍用 proofHint / label）
       guardCategories  guard_categories id 数组（内部折叠用）
     ====================================================================== */
  var PROOF_HINT_ENUM = [
    {
      "id": "proof_closeup",
      "label": "产品特写/质地",
      "material_types": [
        "product_closeup",
        "ingredient_show"
      ],
      "source_pattern": "proof_closeup"
    },
    {
      "id": "proof_half_face",
      "label": "半脸/前后对比",
      "material_types": [
        "half_face"
      ],
      "source_pattern": "proof_half_face"
    },
    {
      "id": "proof_8h",
      "label": "持妆实测/时间打卡",
      "material_types": [
        "wear_test"
      ],
      "source_pattern": "proof_8h"
    },
    {
      "id": "proof_paper",
      "label": "纸巾按压/防水测试",
      "material_types": [
        "wear_test"
      ],
      "source_pattern": "proof_paper"
    },
    {
      "id": "proof_shade",
      "label": "色号试色",
      "material_types": [
        "hand_swatch"
      ],
      "source_pattern": "proof_shade"
    },
    {
      "id": "proof_ingredient",
      "label": "成分/参数展示",
      "material_types": [
        "ingredient_show"
      ],
      "source_pattern": "proof_ingredient"
    },
    {
      "id": "proof_before_after",
      "label": "前后对比",
      "material_types": [
        "half_face",
        "old_material"
      ],
      "source_pattern": "proof_before_after"
    },
    {
      "id": "proof_live_room",
      "label": "直播间实测/主播反馈",
      "material_types": [
        "live_screen"
      ],
      "source_pattern": "proof_live_room"
    },
    {
      "id": "proof_review",
      "label": "真实评价/回购/空瓶",
      "material_types": [
        "old_material",
        "face_talk"
      ],
      "source_pattern": "proof_review"
    },
    {
      "id": "proof_tutorial",
      "label": "教程演示",
      "material_types": [
        "face_talk"
      ],
      "source_pattern": "proof_tutorial"
    },
    {
      "id": "proof_unboxing",
      "label": "包装开箱/赠品陈列",
      "material_types": [
        "unboxing"
      ],
      "source_pattern": null
    },
    {
      "id": "proof_scene",
      "label": "场景空镜/氛围",
      "material_types": [
        "lifestyle_broll"
      ],
      "source_pattern": null
    },
    {
      "id": "proof_text_info",
      "label": "纯字幕信息层",
      "material_types": [
        "text_only"
      ],
      "source_pattern": null
    }
  ];
  var GUARD_CATEGORIES = [
    {
      "id": "activity_unconfirmed",
      "label": "活动未确认不得写数字",
      "example": "价格/赠品/时间未确认时只写“直播间专属”，不写具体数字"
    },
    {
      "id": "absolute_claim",
      "label": "不得绝对化",
      "example": "不写“绝对不脱妆/100% 遮瑕/永久美白/最便宜”"
    },
    {
      "id": "medical_terms",
      "label": "不得医疗化",
      "example": "不写“治疗/消炎/修复受损屏障”"
    },
    {
      "id": "material_real",
      "label": "素材必须真实",
      "example": "前后对比/持妆时长需真实拍摄，不伪造"
    },
    {
      "id": "activity_consistent",
      "label": "机制需与直播间一致",
      "example": "价格/赠品/时间必须与直播间实时信息一致"
    },
    {
      "id": "no_outcome_promise",
      "label": "不承诺效果/成交",
      "example": "不承诺进房人数/成交/ROI"
    },
    {
      "id": "sensitive_skin_care",
      "label": "敏感肌谨慎表述",
      "example": "提示先局部测试，不承诺零刺激"
    },
    {
      "id": "competitor_fair",
      "label": "不贬低竞品",
      "example": "不做拉踩式对比"
    }
  ];
  var BASE_GUARDS = ['absolute_claim', 'medical_terms', 'no_outcome_promise'];
  var GUARD_BY_ROLE_V2 = { mechanism: ['activity_consistent', 'competitor_fair'], cta: ['no_outcome_promise'], proof: ['material_real'], hook: [], product: [] };
  var GUARD_BY_TAG_V2 = { needs_confirm: ['activity_unconfirmed'], needs_evidence: ['material_real'], no_number: [] };
  var PROOF_BY_ROLE_V2 = { hook: ['proof_text_info'], product: ['proof_closeup'], proof: ['proof_half_face', 'proof_8h'], mechanism: ['proof_unboxing'], cta: ['proof_live_room'] };
  var PROOF_BY_CONSTRAINT_V2 = { no_material: ['proof_text_info', 'proof_closeup'], no_face: ['proof_closeup', 'proof_scene'], phone_only: ['proof_closeup'], product_only: ['proof_closeup', 'proof_unboxing'] };
  var PROOF_BY_TAG_V2 = { needs_evidence: ['proof_8h'], no_material_ok: ['proof_text_info'] };
  function deriveProofHintId(line) {
    var out = [];
    function add(k) { if (k && out.indexOf(k) < 0) { out.push(k); } }
    (PROOF_BY_ROLE_V2[line.role] || []).forEach(add);
    (line.constraints || []).forEach(function (c) { (PROOF_BY_CONSTRAINT_V2[c] || []).forEach(add); });
    (line.complianceTags || []).forEach(function (t) { (PROOF_BY_TAG_V2[t] || []).forEach(add); });
    if ((line.categories || []).indexOf('foundation') >= 0) { add('proof_half_face'); }
    if ((line.categories || []).indexOf('cushion') >= 0) { add('proof_before_after'); }
    if (line.text.indexOf('成分') >= 0) { add('proof_ingredient'); }
    if (line.text.indexOf('色号') >= 0) { add('proof_shade'); }
    if (line.text.indexOf('喷水') >= 0 || line.text.indexOf('纸巾') >= 0) { add('proof_paper'); }
    if (line.text.indexOf('8 小时') >= 0 || line.text.indexOf('持妆') >= 0) { add('proof_8h'); }
    if (line.text.indexOf('开箱') >= 0 || line.text.indexOf('赠品') >= 0) { add('proof_unboxing'); }
    if (line.text.indexOf('教程') >= 0) { add('proof_tutorial'); }
    return out.slice(0, 3);
  }
  function deriveGuardCategories(line) {
    var out = BASE_GUARDS.slice();
    function add(k) { if (k && out.indexOf(k) < 0) { out.push(k); } }
    (GUARD_BY_ROLE_V2[line.role] || []).forEach(add);
    (line.complianceTags || []).forEach(function (t) { (GUARD_BY_TAG_V2[t] || []).forEach(add); });
    if (line.role === 'proof' || (line.complianceTags || []).indexOf('needs_evidence') >= 0) { add('material_real'); }
    if (line.text.indexOf('敏感肌') >= 0 || line.text.indexOf('闷痘') >= 0) { add('sensitive_skin_care'); }
    if (line.text.indexOf('普通粉底') >= 0 || line.text.indexOf('对比') >= 0) { add('competitor_fair'); }
    return out;
  }
  LINES.forEach(function (l) {
    l.proofHint = deriveProofHint(l);
    l.guard = deriveGuard(l);
    l.proofHintId = deriveProofHintId(l);
    l.guardCategories = deriveGuardCategories(l);
  });
  function getLine(id) {
    for (var i = 0; i < LINES.length; i++) { if (LINES[i].id === id) { return LINES[i]; } }
    return null;
  }

  /* ======================================================================
     约束安全写法（无素材/不露脸/活动未确认/只有手机）
     ====================================================================== */
  var safeFallbacks = {
    no_material: {
      label: '无素材',
      S1: { text: '手头没有实拍？先拍产品特写 + 字幕说明，后面再补对比。', subtitle: '没素材也能拍' },
      S2: { text: '用官方图/旧图做对比卡，标注"示意图，以实物为准"。', subtitle: '示意图以实物为准' },
      S3: { text: '机制以直播间为准，视频里不写具体数字。', subtitle: '机制以直播间为准' },
      S4: { text: '先点关注，直播里看实物再决定。', subtitle: '直播里看实物' }
    },
    no_face: {
      label: '不露脸',
      S1: { text: '不出脸也能说清楚：只拍手和产品，三个角度看出质地。', subtitle: '不露脸也能拍' },
      S2: { text: '手部试色 + 产品特写，配合字幕讲色号和质地。', subtitle: '手部试色看色号' },
      S3: { text: '机制以直播间为准，进直播间我再细讲。', subtitle: '机制直播间讲' },
      S4: { text: '进直播间发你的肤色，我打字帮你选色号。', subtitle: '发肤色帮你选' }
    },
    activity_unconfirmed: {
      label: '活动未确认',
      S1: { text: '今天直播间有安排，但具体价格和赠品以直播间为准。', subtitle: '以直播间为准' },
      S2: { text: '先看产品本身，活动机制定了我在直播间说。', subtitle: '先看产品' },
      S3: { text: '这次活动还没定，我先讲产品；定了第一时间在直播间说。', subtitle: '活动未定' },
      S4: { text: '先进直播间听机制，别急着在视频里下单。', subtitle: '先进直播间听' }
    },
    phone_only: {
      label: '只有手机',
      S1: { text: '一部手机就能拍：窗边自然光 + 桌面三个机位。', subtitle: '一部手机就能拍' },
      S2: { text: '手机靠近产品 20cm，手动对焦，别开美颜拍细节。', subtitle: '原相机拍细节' },
      S3: { text: '机制以直播间为准，手机拍清楚产品就行。', subtitle: '拍清楚产品' },
      S4: { text: '点关注，直播开始你就能看到我。', subtitle: '点关注不迷路' }
    },
    product_only: {
      label: '只有产品',
      S1: { text: '只有产品也能讲：三个特写——包装、质地、上手。', subtitle: '三个特写讲产品' },
      S2: { text: '包装正面/背面成分/质地三连拍，配字幕说明。', subtitle: '包装成分质地' },
      S3: { text: '权益以直播间为准，产品本身先看清楚。', subtitle: '产品先看清' },
      S4: { text: '想了解更多的，点进直播间问我。', subtitle: '进直播间问' }
    }
  };

  /* ------------------------------------------------------------ 工具 */
  function isArr(x) { return Object.prototype.toString.call(x) === '[object Array]'; }
  function has(arr, val) { return isArr(arr) && (arr.indexOf('*') >= 0 || arr.indexOf(val) >= 0); }

  function matchLine(line, q) {
    q = q || {};
    if (!has(line.archetypes, q.archetype)) { return false; }
    if (!has(line.categories, q.category)) { return false; }
    if (!has(line.intents, q.intent)) { return false; }
    if (!has(line.goals, q.goal)) { return false; }
    if (!has(line.scenes, q.liveStatus)) { return false; }
    if (!has(line.constraints, q.constraint)) { return false; }
    return true;
  }
  function relevance(line, q) {
    var r = 0;
    if (q.archetype && line.archetypes.indexOf(q.archetype) >= 0) { r += 4; }
    if (q.category && line.categories.indexOf(q.category) >= 0) { r += 3; }
    if (q.constraint && line.constraints.indexOf(q.constraint) >= 0) { r += 3; }
    if (q.goal && line.goals.indexOf(q.goal) >= 0) { r += 1; }
    if (q.liveStatus && line.scenes.indexOf(q.liveStatus) >= 0) { r += 1; }
    return r;
  }

  function fill(text, vars) {
    var v = vars || {};
    return String(text || '').replace(/\{(\w+)\}/g, function (m, key) {
      return v[key] == null ? '' : String(v[key]);
    });
  }

  /**
   * 取台词
   * @param {Object} q {stage, role, archetype, category, intent, goal, liveStatus, constraint}
   * @param {Object} opts {limit=8, vars, excludeIds}
   */
  function pick(q, opts) {
    var o = opts || {};
    var query = q || {};
    var limit = o.limit == null ? 8 : o.limit;
    var exclude = {};
    (o.excludeIds || []).forEach(function (id) { exclude[id] = 1; });
    var list = LINES.filter(function (line) {
      if (exclude[line.id]) { return false; }
      if (query.stage && line.stage !== query.stage) { return false; }
      if (query.role && line.role !== query.role) { return false; }
      return matchLine(line, query);
    });
    list.sort(function (a, b) {
      var ra = relevance(a, query), rb = relevance(b, query);
      if (ra !== rb) { return rb - ra; }
      return LINES.indexOf(a) - LINES.indexOf(b);
    });
    return list.slice(0, limit).map(function (line) {
      return {
        id: line.id, stage: line.stage, role: line.role,
        text: fill(line.text, o.vars), subtitle: line.subtitle,
        condition: { archetypes: line.archetypes, intents: line.intents, goals: line.goals, categories: line.categories, scenes: line.scenes, constraints: line.constraints },
        complianceTags: line.complianceTags.slice(),
        tone: line.tone, source: 'script_copy'
      };
    });
  }

  /** 钩子：优先匹配 archetype/category/constraint，找不到退回通用钩子 */
  function hookLine(opts) {
    var o = opts || {};
    var res = pick({ stage: 'S1', role: 'hook', archetype: o.archetype, category: o.category, liveStatus: o.liveStatus, constraint: o.constraint }, { limit: 3, vars: o.vars });
    if (!res.length) {
      res = pick({ stage: 'S1', role: 'hook' }, { limit: 3, vars: o.vars });
    }
    return res[0] || null;
  }

  /** 进房引导：按目标/直播状态/活动确认生成 */
  function ctaLine(opts) {
    var o = opts || {};
    if (o.activityConfirmed === false && o.liveStatus === 'live_now') {
      return { text: '现在点左下角进直播间，报视频有专属安排，我在里面等你。', subtitle: '点进直播间', complianceTags: ['safe', 'no_number'] };
    }
    if (o.liveStatus === 'upcoming' && o.time) {
      return { text: fill('{time}开播，点关注+预约，开播第一时间提醒你。', { time: o.time }), subtitle: '点预约不迷路', complianceTags: ['needs_confirm'] };
    }
    if (o.liveStatus === 'undecided') {
      return { text: '直播时间还没定，先点关注，定了我发视频说。', subtitle: '点关注等通知', complianceTags: ['safe'] };
    }
    if (o.goal === 'cart') {
      return { text: '想直接拍的点左下角小黄车；想听讲解的，进直播间。', subtitle: '小黄车或进直播间', complianceTags: ['safe'] };
    }
    return { text: '现在点左下角进直播间，报视频有专属安排，我在里面等你。', subtitle: '点进直播间', complianceTags: ['safe', 'no_number'] };
  }

  var subtitleLibrary = [
    '下午卡粉的看这条', '8 小时实拍', '半边脸对比', '油皮实测', '干皮实测',
    '色号怎么选', '质地实拍', '不吹不黑', '以直播间为准', '点关注不迷路',
    '进去报视频', '我按肤质帮你选', '先试再买', '敏感肌先局部试', '活动未定',
    '只有产品也能拍', '手机实拍', '原相机无美颜', '评论区问我', '今晚见（预告用）'
  ];

  /* -------------------------------------------------- 自检 / 导出 */
  /* ======================================================================
     时间轴段表（对齐 product-script 引擎）
       30s 5 段：S1 钩子 0–3 / S2 产品与利益 3–10 / S3 证明与演示 10–20 /
                 S4 机制与权益 20–28 / S5 进房引导 28–30
       60s 8 段：S1 钩子 0–4 / S2 产品与人群 4–12 / S3 证明与演示 12–22 /
                 S4 追加证明 22–32 / S5 机制 32–40 / S6 权益与紧迫 40–48 /
                 S7 人群适配与顾虑 48–55 / S8 进房引导 55–60
       15/45/90s 按最近基准等比缩放，段名不变。
     段→台词库 stage/role 映射：
       S1→S1/hook；S2→S2/product；S3/S4→S2/proof；S5/S6→S3/mechanism；
       S7→S2/product（人群适配，可混 proof）；S8→S4/cta。
     ====================================================================== */
  var SEGMENTS_30 = [
    { id: 'S1', name: '钩子', start: 0, end: 3, stage: 'S1', role: 'hook', purpose: '3 秒抓人' },
    { id: 'S2', name: '产品与利益', start: 3, end: 10, stage: 'S2', role: 'product', purpose: '说清产品与核心利益' },
    { id: 'S3', name: '证明与演示', start: 10, end: 20, stage: 'S2', role: 'proof', purpose: '上脸/对比/测试证明' },
    { id: 'S4', name: '机制与权益', start: 20, end: 28, stage: 'S3', role: 'mechanism', purpose: '活动/权益/购买理由' },
    { id: 'S5', name: '进房引导', start: 28, end: 30, stage: 'S4', role: 'cta', purpose: '进直播间指令' }
  ];
  var SEGMENTS_60 = [
    { id: 'S1', name: '钩子', start: 0, end: 4, stage: 'S1', role: 'hook', purpose: '4 秒抓人' },
    { id: 'S2', name: '产品与人群', start: 4, end: 12, stage: 'S2', role: 'product', purpose: '产品+人群定位' },
    { id: 'S3', name: '证明与演示', start: 12, end: 22, stage: 'S2', role: 'proof', purpose: '第一次证明' },
    { id: 'S4', name: '追加证明', start: 22, end: 32, stage: 'S2', role: 'proof', purpose: '第二证据/对比' },
    { id: 'S5', name: '机制', start: 32, end: 40, stage: 'S3', role: 'mechanism', purpose: '购买理由' },
    { id: 'S6', name: '权益与紧迫', start: 40, end: 48, stage: 'S3', role: 'mechanism', purpose: '权益+紧迫' },
    { id: 'S7', name: '人群适配与顾虑', start: 48, end: 55, stage: 'S2', role: 'product', purpose: '色号/肤质/顾虑拆除' },
    { id: 'S8', name: '进房引导', start: 55, end: 60, stage: 'S4', role: 'cta', purpose: '进直播间指令' }
  ];
  function round1(v) { return Math.round(v * 10) / 10; }
  function scaleSegments(base, baseDuration, duration) {
    var scale = duration / baseDuration;
    return base.map(function (s) {
      var start = round1(s.start * scale), end = round1(s.end * scale);
      return {
        id: s.id, name: s.name, stage: s.stage, role: s.role, purpose: s.purpose,
        start: start, end: end, duration_s: round1(end - start),
        start_label: start + '-' + end + 's'
      };
    });
  }
  /** 按目标时长取分秒段表：15/30 用 30s 基准；45/60/90 用 60s 基准等比缩放 */
  function segmentsFor(duration) {
    var d = Number(duration) || 30;
    if (d <= 30) { return scaleSegments(SEGMENTS_30, 30, d); }
    return scaleSegments(SEGMENTS_60, 60, d);
  }
  /** 某 stage 对应的段（30s/60s 通用）；stage 为 S1–S4 */
  function stageSegments(stage, duration) {
    return segmentsFor(duration || 30).filter(function (s) { return s.stage === stage; });
  }
  /** proofHintId(13 类) → product-script 镜头类型（product/hand/face/before_after/test/ingredient/shade/video） */
  var PROOF_HINT_TO_SHOT_TYPE = {
    proof_closeup: 'product',
    proof_half_face: 'before_after',
    proof_8h: 'test',
    proof_paper: 'test',
    proof_shade: 'shade',
    proof_ingredient: 'ingredient',
    proof_before_after: 'before_after',
    proof_live_room: 'video',
    proof_review: 'video',
    proof_tutorial: 'hand',
    proof_unboxing: 'product',
    proof_scene: 'video',
    proof_text_info: 'video'
  };
  function shotTypeFor(proofHintId) {
    if (Array.isArray(proofHintId)) {
      for (var i = 0; i < proofHintId.length; i++) {
        if (PROOF_HINT_TO_SHOT_TYPE[proofHintId[i]]) { return PROOF_HINT_TO_SHOT_TYPE[proofHintId[i]]; }
      }
      return null;
    }
    return PROOF_HINT_TO_SHOT_TYPE[proofHintId] || null;
  }

  function stats() {
    var byStage = {}, byRole = {}, tags = {};
    LINES.forEach(function (l) {
      byStage[l.stage] = (byStage[l.stage] || 0) + 1;
      byRole[l.role] = (byRole[l.role] || 0) + 1;
      (l.complianceTags || []).forEach(function (t) { tags[t] = (tags[t] || 0) + 1; });
    });
    return { totalLines: LINES.length, subtitles: subtitleLibrary.length, byStage: byStage, byRole: byRole, complianceTags: tags, fallbackSets: Object.keys(safeFallbacks).length, withProofHint: LINES.filter(function (l) { return !!l.proofHint; }).length, withGuard: LINES.filter(function (l) { return !!l.guard; }).length, withProofHintId: LINES.filter(function (l) { return !!l.proofHintId; }).length, withGuardCategories: LINES.filter(function (l) { return l.guardCategories && l.guardCategories.length; }).length };
  }

  function validate() {
    var errors = [], warnings = [];
    var ids = {};
    if (LINES.length < 80) { errors.push('台词不足 80 条：' + LINES.length); }
    var allowedStages = ['S1', 'S2', 'S3', 'S4'];
    var allowedRoles = ['hook', 'product', 'proof', 'mechanism', 'cta'];
    LINES.forEach(function (l) {
      if (!l.id || ids[l.id]) { errors.push('id 重复/缺失：' + (l.id || '?')); }
      ids[l.id] = 1;
      if (allowedStages.indexOf(l.stage) < 0) { errors.push(l.id + ' stage 非法'); }
      if (allowedRoles.indexOf(l.role) < 0) { errors.push(l.id + ' role 非法'); }
      ['archetypes', 'intents', 'goals', 'categories', 'scenes', 'constraints'].forEach(function (k) {
        if (!isArr(l[k]) || !l[k].length) { errors.push(l.id + ' 缺少适用条件 ' + k); }
      });
      if (!l.text || l.text.length < 6) { errors.push(l.id + ' 台词过短'); }
      if (!l.subtitle) { errors.push(l.id + ' 缺字幕重点'); }
      if (l.subtitle && l.subtitle.length > 14) { warnings.push(l.id + ' 字幕超过 14 字：' + l.subtitle); }
      if (!l.condition) { errors.push(l.id + ' 缺适用条件说明'); }
      if (!l.proofHint) { errors.push(l.id + ' 缺 proofHint（证明/拍摄提示）'); }
      if (!l.guard) { errors.push(l.id + ' 缺 guard（内部合规提示）'); }
      if (!l.proofHintId) { errors.push(l.id + ' 缺 proofHintId'); }
      if (!isArr(l.guardCategories) || !l.guardCategories.length) { errors.push(l.id + ' 缺 guardCategories'); }
      if (!isArr(l.complianceTags) || !l.complianceTags.length) { errors.push(l.id + ' 缺合规标签'); }
    });
    // 合规冒烟：safe 标签不得命中 block（活动未确认场景）
    try {
      var C = root.COMPLIANCE;
      if (C && C.checkText) {
        LINES.forEach(function (l) {
          if (l.complianceTags.indexOf('safe') < 0) { return; }
          var r = C.checkText(l.text, { activityConfirmed: false });
          if (r.level === 'block') {
            errors.push(l.id + ' 标 safe 但命中合规 block：' + r.hits.map(function (h) { return h.matched; }).join('/'));
          }
        });
      }
    } catch (e) { warnings.push('合规冒烟跳过：' + e.message); }
    // 安全写法完整性
    ['no_material', 'no_face', 'activity_unconfirmed', 'phone_only', 'product_only'].forEach(function (k) {
      var f = safeFallbacks[k];
      if (!f) { errors.push('缺少安全写法：' + k); return; }
      ['S1', 'S2', 'S3', 'S4'].forEach(function (s) {
        if (!f[s] || !f[s].text) { errors.push('安全写法 ' + k + ' 缺 ' + s); }
      });
    });
    if (SEGMENTS_30.length !== 5) { errors.push('SEGMENTS_30 段数应为 5'); }
    if (SEGMENTS_60.length !== 8) { errors.push('SEGMENTS_60 段数应为 8'); }
    [30, 60].forEach(function (dur) {
      var segs = segmentsFor(dur);
      if (segs[segs.length - 1].end !== dur) { errors.push('segmentsFor(' + dur + ') 末段结束不等于 ' + dur); }
      for (var si = 1; si < segs.length; si++) { if (segs[si].start !== segs[si - 1].end) { errors.push('segmentsFor(' + dur + ') 段不连续'); } }
    });
    if (Object.keys(PROOF_HINT_TO_SHOT_TYPE).length !== PROOF_HINT_ENUM.length) { errors.push('镜头类型映射与 proofHint 枚举数量不一致'); }
    try {
      var p = pick({ stage: 'S1', archetype: 'K2', category: 'foundation' });
      if (!p.length) { errors.push('pick 冒烟失败'); }
      if (!hookLine({ archetype: 'K1' })) { errors.push('hookLine 冒烟失败'); }
      if (!ctaLine({ liveStatus: 'upcoming', time: '今晚 8 点' })) { errors.push('ctaLine 冒烟失败'); }
    } catch (e2) { errors.push('函数冒烟失败：' + e2.message); }
    return { ok: errors.length === 0, errors: errors, warnings: warnings, stats: stats(), version: VERSION };
  }

  function toJSON() {
    return {
      schema_version: VERSION, updated_at: UPDATED_AT,
      categoryLabels: categoryLabels, painLabels: painLabels,
      sellingPointLabels: sellingPointLabels, proofLabels: proofLabels,
      stages: STAGES, roles: ROLES, goals: GOALS, liveStatus: LIVE_STATUS,
      lines: LINES, subtitleLibrary: subtitleLibrary, safeFallbacks: safeFallbacks,
      durationHints: { '30': SEGMENTS_30, '60': SEGMENTS_60 },
      shotTypeMap: PROOF_HINT_TO_SHOT_TYPE,
      proofHintEnum: PROOF_HINT_ENUM,
      guardCategories: GUARD_CATEGORIES
    };
  }

  return {
    version: VERSION,
    updatedAt: UPDATED_AT,
    stages: STAGES,
    roles: ROLES,
    goals: GOALS,
    liveStatus: LIVE_STATUS,
    categoryLabels: categoryLabels,
    painLabels: painLabels,
    sellingPointLabels: sellingPointLabels,
    proofLabels: proofLabels,
    lines: LINES,
    subtitleLibrary: subtitleLibrary,
    safeFallbacks: safeFallbacks,
    getLine: getLine,
    hintFields: { proofHintEnum: PROOF_HINT_ENUM, guardCategories: GUARD_CATEGORIES },
    durationHints: { '30': SEGMENTS_30, '60': SEGMENTS_60 },
    segmentsFor: segmentsFor,
    stageSegments: stageSegments,
    proofHintToShotType: PROOF_HINT_TO_SHOT_TYPE,
    shotTypeFor: shotTypeFor,
    pick: pick,
    hookLine: hookLine,
    ctaLine: ctaLine,
    fill: fill,
    stats: stats,
    validate: validate,
    toJSON: toJSON
  };
});
