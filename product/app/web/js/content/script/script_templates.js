/* =============================================================================
   LIVEFLOW Quant Studio · content/script/script_templates.js
   可照拍脚本模板库 + 生成规则数据（v1.0.0）
   -----------------------------------------------------------------------------
   数据来源与依据：
   - work/product_design/product_architecture_v2_customer.md §4（脚本产物结构）
   - deliverables/skills/daoliu-quant/references/optimization_playbook.md
     （四阶段结构 S1-S4、钩子/证明/机制/CTA 分类、时长健康线、合规边界）
   - 5 个冻结样例（43/47/53/31/15）的真实时间轴文案与分类结论（仅学结构，不抄原句）
   - 内容层 advice_library.js / plain_language.js 的商家可读语气

   导出：window.SCRIPT_TEMPLATES（UMD，也可 node require）
   - TEMPLATES：≥60 条模板（实际 110+），字段见下
   - CATEGORIES / MATERIALS / STRUCTURES / COMPLIANCE_RULES / DISCLAIMERS
   模板字段：
     id            唯一 ID（前缀：H 钩子 / PR 产品 / PF 证明 / MC 机制 / RT 权益 / AU 人群 / CT CTA）
     kind          hook|product|proof|mechanism|rights|audience|cta
     forms         ['K1'..'K6'|'*'] 适用内容形态
     intents       ['A','B1','B2'|'*'] 适用导流意图
     goals         ['enter_room','add_cart','preheat'|'*'] 适用目标
     categories    ['foundation','cushion','powder','primer'|'*'] 适用底妆品类
     text          口播台词模板（可直接念；{slot} 由引擎填充）
     visual        画面模板（动作/画面）
     vsteps        （可选）2 个以上画面动作，用于拆镜头
     subtitle      字幕重点（≤12 字，含 {slot} 占位；引擎二次校验）
     strength      1-3（钩子强度 / 证明力 / 机制强度 / CTA 强度）
     priority      1-5（越高越优先）
     needs         [] 需要的条件：face/hand/price/gift/time/limit/shade/ingredient/test/long_test/outdoor/studio/self_use/transcript
     avoids        [] 互斥约束标签：no_face/no_material/phone_only/no_outdoor/short_test/no_activity
     numeric       true = 含活动数字，必须“活动已确认”且详情齐全才可用
     simple        true = 低素材门槛（无素材/只有手机时优先）
     tags          [] 偏好标签（short_test_safe / no_face_safe / no_material_safe / phone_safe）
     conditions    适用条件（人话，UI 展示 / 文档用）
     source        依据（playbook 章节 / 样例结构）
   ========================================================================== */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  root.SCRIPT_TEMPLATES = api;
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
})(typeof window !== 'undefined' ? window : globalThis, function (root) {
  'use strict';

  var VERSION = '1.0.0';
  var UPDATED_AT = '2026-11-06';

  /* ------------------------------------------------------------------ 品类 */
  var CATEGORIES = {
    foundation: {
      id: 'foundation', label: '粉底液', aliases: ['粉底', '粉底液', 'foundation', 'liquid foundation'],
      pain: '下午卡粉斑驳', pain_long: '早上好好的，下午鼻翼卡粉、脸颊斑驳，越补越厚',
      point: '持妆不暗沉', points: ['持妆不暗沉', '服帖不卡粉', '遮瑕自然', '色号适配黄黑皮'],
      scene: '通勤/上班', demo: '半边脸对比 + 纸巾按压 + 色号试色',
      material_plan: ['产品实物', '手部试色', '半边脸上妆对比'],
      hook_angles: ['痛点直击', '效果展示', '真人体验']
    },
    cushion: {
      id: 'cushion', label: '气垫', aliases: ['气垫', '气垫bb', 'cushion'],
      pain: '浮粉假面', pain_long: '一拍就浮粉，补妆越补越厚，下午妆面发灰',
      point: '一拍服帖', points: ['一拍服帖', '补妆不厚重', '自带粉扑方便', '遮瑕中等偏上'],
      scene: '通勤补妆', demo: '半脸拍打上妆 + 补妆演示 + 色号对比',
      material_plan: ['产品实物', '粉扑特写', '半脸上妆对比'],
      hook_angles: ['痛点直击', '效率展示', '自用分享']
    },
    powder: {
      id: 'powder', label: '散粉', aliases: ['散粉', '蜜粉', '定妆粉', 'powder', 'setting powder'],
      pain: '出油斑驳', pain_long: 'T 区一出油妆就糊，补散粉又卡粉起皮',
      point: '控油定妆', points: ['控油定妆', '粉质细腻', '磨皮不假白', '不飞粉卡粉'],
      scene: '夏天/通勤', demo: 'T 区定妆前后 + 纸巾按压 + 粉质特写',
      material_plan: ['产品实物', '粉扑/刷子特写', '半脸定妆对比'],
      hook_angles: ['痛点直击', '效果展示', '教程演示']
    },
    primer: {
      id: 'primer', label: '妆前', aliases: ['妆前', '妆前乳', '隔离', 'primer', 'makeup primer'],
      pain: '搓泥卡纹', pain_long: '妆前没选对，粉底一上就搓泥，鼻翼卡纹显脏',
      point: '填平毛孔更服帖', points: ['填平毛孔', '后续更服帖', '不搓泥', '改善卡纹'],
      scene: '化妆前打底', demo: '毛孔特写前后 + 搓泥对比 + 质地延展',
      material_plan: ['产品实物', '手部质地演示', '局部毛孔对比'],
      hook_angles: ['痛点直击', '教程演示', '成分/质地']
    }
  };

  /* -------------------------------------------------------------- 素材目录 */
  /* fallback = “暂无→替代方案”，脚本素材清单里逐项展示，永不空 */
  var MATERIALS = {
    product: { key: 'product', label: '产品实物（正装+包装）', type: '道具', required: true,
      fallback: '暂无实物 → 用官方产品图/渲染图 + 参数字幕，注明“以实物为准”', tags: ['product'] },
    hand: { key: 'hand', label: '手部试色/质地演示', type: '画面', required: false,
      fallback: '暂无手部素材 → 拍产品静物特写 + 质地涂抹在手臂/纸巾上', tags: ['hand'] },
    face: { key: 'face', label: '真人上脸（可选半脸/局部）', type: '人员', required: false,
      fallback: '不露脸 → 只拍半脸局部（嘴角以下）、手部试色 + 产品特写，字幕承担信息', tags: ['face'] },
    before_after: { key: 'before_after', label: '使用前后对比（同光线同角度）', type: '证明', required: false,
      fallback: '暂无对比素材 → 现场拍“左脸/右脸”或“手背左右”即时对比，一条视频内完成', tags: ['before_after'] },
    test: { key: 'test', label: '持妆/防水/刮蹭测试素材', type: '证明', required: false,
      fallback: '不能长时间测试 → 改为 30 秒小测试（纸巾按压/喷水/刮蹭），口播说明“短时演示”', tags: ['test'] },
    ingredient: { key: 'ingredient', label: '成分表/官方资料截图', type: '证明', required: false,
      fallback: '暂无成分资料 → 只讲质地与使用感受，不编造成分功效', tags: ['ingredient'] },
    shade: { key: 'shade', label: '色号卡/试色对比', type: '证明', required: false,
      fallback: '暂无色号卡 → 用字幕列出“白皙/自然/健康”三个方向，引导直播间看实时试色', tags: ['shade'] },
    video: { key: 'video', label: '已有产品/直播片段', type: '素材', required: false,
      fallback: '暂无旧素材 → 全部新拍；预算紧就一机位拍完，后期加字幕与贴片', tags: ['video'] },
    phone: { key: 'phone', label: '手机（固定机位即可）', type: '设备', required: true,
      fallback: '只有手机 → 靠窗自然光 + 白墙背景 + 固定支架，画面占比与对焦优先', tags: ['phone'] },
    light: { key: 'light', label: '补光灯/环形灯', type: '设备', required: false,
      fallback: '没有补光灯 → 白天靠窗拍，正面柔光，避免顶光与逆光', tags: ['light'] },
    location: { key: 'location', label: '干净背景的室内场地', type: '场地', required: true,
      fallback: '不能外拍 → 家里白墙/梳妆台一角，清空杂物，画面只留产品和手', tags: ['location'] },
    props: { key: 'props', label: '道具（粉扑/纸巾/色卡/杯子）', type: '道具', required: false,
      fallback: '暂无道具 → 用最少的纸巾+粉扑替代，或在后期加箭头/圈注说明', tags: ['props'] },
    live_info: { key: 'live_info', label: '直播间入口信息（时间/暗号/权益）', type: '信息', required: true,
      fallback: '开播时间未定 → 用“点关注+预约，开播提醒”通用话术，不写具体时间', tags: ['live_info'] },
    activity_proof: { key: 'activity_proof', label: '活动信息确认（价格/赠品/时间/限制）', type: '合规', required: false,
      fallback: '活动未确认 → 全片不写价格/赠品数字，机制段改为“以直播间实时为准”', tags: ['activity'] }
  };

  /* ------------------------------------------------ 30s / 60s 分秒结构 */
  var STRUCTURES = {
    30: [
      { id: 'S1', name: '钩子', start: 0, end: 3, purpose: '3 秒内点名人群与问题/利益，给出看下去的理由',
        kinds: ['hook'], count: 1, visual_steps: 2, shot_size: '中近景', camera: '手机/相机正对人物或产品',
        transition: '硬切 + 音效强调', tips: ['首帧就给结果或反差', '前 3 秒安排 2 个镜头，别一镜到底'],
        overlay: '右上角人群/问题关键词（≤6 字）', default_action: '人物或产品正对镜头，开口第一句点名人群' },
      { id: 'S2', name: '产品与利益', start: 3, end: 10, purpose: '说清产品是什么、解决什么问题、适合谁',
        kinds: ['product'], count: 2, visual_steps: 2, shot_size: '近景/特写', camera: '产品平视 + 手部动作',
        transition: '推近 / 切特写', tips: ['产品占画面 1/3 以上', '口播卖点 0.5 秒内画面给对应证据'],
        overlay: '产品名 + 核心卖点贴片', default_action: '手持产品展示正面/背面，指一下关键信息' },
      { id: 'S3', name: '证明与演示', start: 10, end: 20, purpose: '至少 1 个可验证的证明时刻（上脸/对比/测试）',
        kinds: ['proof'], count: 2, visual_steps: 3, shot_size: '特写为主', camera: '固定机位，避免晃动',
        transition: '前后对比硬切 / 分屏', tips: ['画面必须给到结果，口播点名“现在看这里”', '演示过程不剪辑或标注加速'],
        overlay: '对比前后标注（前/后）+ 关键参数', default_action: '固定机位对准演示区域，手部或半脸入画' },
      { id: 'S4', name: '机制与权益', start: 20, end: 28, purpose: '给出现在下单/进房的理由（机制+权益+紧迫）',
        kinds: ['mechanism', 'rights'], count: 2, visual_steps: 2, shot_size: '近景 + 贴片', camera: '产品与贴片同框',
        transition: '贴片弹出 + 音效', tips: ['价格/赠品只写已确认信息', '机制贴片与口播逐句同步'],
        overlay: '活动信息贴片（已确认才写数字）', default_action: '产品放画面 1/2，角标弹出活动信息' },
      { id: 'S5', name: '进房引导', start: 28, end: 30, purpose: '明确进房指令 + 理由 + 时间',
        kinds: ['cta'], count: 1, visual_steps: 1, shot_size: '近景 / 产品+箭头', camera: '正对镜头，口播清楚',
        transition: '贴片收尾（箭头/倒计时）', tips: ['手势指向左下角', '结尾 2 秒留足口播空间'],
        overlay: '箭头 + “进直播间”贴片', default_action: '人物指向画面左下角，口播进房指令' }
    ],
    60: [
      { id: 'S1', name: '钩子', start: 0, end: 4, purpose: '点名人群+问题，给出看下去的理由（可 3 秒内两次钩子）',
        kinds: ['hook'], count: 1, visual_steps: 2, shot_size: '中近景', camera: '正对人物/产品',
        transition: '硬切 + 音效', tips: ['先给结果再给悬念', '首帧字幕点人群'],
        overlay: '人群/问题关键词', default_action: '人物或产品正对镜头，第一句点名人群' },
      { id: 'S2', name: '产品与人群', start: 4, end: 12, purpose: '产品是什么、核心利益、适合谁',
        kinds: ['hook', 'product'], count: 2, visual_steps: 2, shot_size: '近景/特写', camera: '产品平视 + 手部',
        transition: '推近 / 切特写', tips: ['一条视频只打 1 个主卖点', '产品与人群信息同屏'],
        overlay: '产品名 + 人群/卖点贴片', default_action: '展示产品并说明适合人群' },
      { id: 'S3', name: '证明与演示', start: 12, end: 22, purpose: '主证明：上脸/对比/测试，给出可验证结果',
        kinds: ['proof'], count: 2, visual_steps: 3, shot_size: '特写为主', camera: '固定机位',
        transition: '对比硬切/分屏', tips: ['结果镜头至少停留 1.5 秒', '口播与画面逐句对齐'],
        overlay: '对比标注 + 关键参数', default_action: '固定机位完成核心演示' },
      { id: 'S4', name: '追加证明', start: 22, end: 32, purpose: '补第二个证据：持妆/成分/色号适配，增强可信度',
        kinds: ['proof', 'product'], count: 2, visual_steps: 2, shot_size: '特写/近景', camera: '固定机位',
        transition: '切镜 + 字幕承接', tips: ['第二个证据要与主证明不同维度', '别堆卖点，只补一个'],
        overlay: '参数/色号/成分信息贴片', default_action: '补拍另一维度证据（如色号或成分）' },
      { id: 'S5', name: '机制', start: 32, end: 40, purpose: '说清购买机制：价格/赠品/套装（已确认才写数字）',
        kinds: ['mechanism'], count: 2, visual_steps: 2, shot_size: '近景 + 贴片', camera: '产品与贴片同框',
        transition: '贴片弹出', tips: ['先证明再让利，机制不要挤占证明段', '贴片与口播一致'],
        overlay: '价格/赠品贴片（确认后）', default_action: '产品与活动贴片同框' },
      { id: 'S6', name: '权益与紧迫', start: 40, end: 48, purpose: '限时/专属/保障，给出现在就进房的理由',
        kinds: ['rights', 'mechanism'], count: 2, visual_steps: 2, shot_size: '近景 + 贴片', camera: '正对镜头',
        transition: '贴片 + 节奏加快', tips: ['紧迫感要有依据，不天天“最后一天”', '保障规则说清楚'],
        overlay: '时间/库存/专属贴片', default_action: '口播权益，画面加倒计时/角标' },
      { id: 'S7', name: '人群适配与顾虑', start: 48, end: 55, purpose: '谁适合/谁不适合 + 回应购买顾虑，降低决策门槛',
        kinds: ['audience'], count: 1, visual_steps: 2, shot_size: '近景', camera: '正对镜头/半脸',
        transition: '字幕承接（Q&A 感）', tips: ['给“谁不适合”同样重要', '用短句回答一个具体顾虑'],
        overlay: 'Q&A 字幕 / 肤质色号对照', default_action: '人物对着镜头回答常见顾虑' },
      { id: 'S8', name: '进房引导', start: 55, end: 60, purpose: '明确进房指令 + 理由 + 时间/专属福利',
        kinds: ['cta'], count: 1, visual_steps: 1, shot_size: '近景 / 产品+箭头', camera: '正对镜头',
        transition: '贴片收尾', tips: ['三件套：机制一句 → 进房指令一句 → 时间/专属一句', '手势指向左下角'],
        overlay: '箭头 + “进直播间” + 时间贴片', default_action: '人物指向左下角，给进房指令' }
    ]
  };

  /* ------------------------------------------------------------ 合规规则 */
  /* 词表用于生成后自检；命中 blocker 的脚本不允许直接发布。 */
  var COMPLIANCE_RULES = [
    { id: 'absolute', severity: 'blocker', label: '绝对化用语',
      terms: ['全网最', '史上最', '第一品牌', '国家级', '世界级', '顶级', '最高级', '最便宜', '最好用', '最强', '绝无仅有', '独一无二', '唯一'],
      patterns: [], note: '广告法禁用绝对化用语，改为“我用下来/同类里/个人感受”。' },
    { id: 'guarantee', severity: 'blocker', label: '效果保证/承诺',
      terms: ['100%', '百分百', '保证', '包治', '永久', '根治', '零风险', '稳赚', '必爆', '躺赚', '无副作用', '药效'],
      patterns: ['(一定|肯定|必然)(能|可以|会)?(有效|变白|不脱妆|不脱|解决|遮住|去掉|变好)', '(永久|彻底)(解决|不脱|遮住|去掉)', '(保证|承诺).{0,6}(效果|有效|进房|成交)'],
      note: '不承诺效果/成交/进房，改为“我自己的感受是/你可以进直播间看真实效果”。' },
    { id: 'money', severity: 'blocker', label: '收益/数据承诺',
      terms: ['GMV', 'ROI', '日入', '月入', '回本', '成交额', '带货额', '卖爆', '翻倍'],
      patterns: ['(保证|稳定|轻松).{0,4}(赚钱|盈利|进房|成交)'],
      note: '内容创作建议不承诺流量、进房与成交数据。' },
    { id: 'medical', severity: 'blocker', label: '医疗/功效违规',
      terms: ['消炎', '治疗', '治愈', '杀菌', '抗过敏', '医美级', '药妆', '修复破损'],
      patterns: [], note: '化妆品不得宣称医疗功效，改为“使用感受/妆效”。' },
    { id: 'hype', severity: 'warning', label: '夸大表达（慎用）',
      terms: ['封神', '天花板', '宇宙第一', '绝绝子', '永不脱妆', '永远不脱', '闭眼入'],
      patterns: [], note: '慎用夸张词，容易被判夸大宣传，改为具体证据。' },
    { id: 'price_mislead', severity: 'warning', label: '价格误导风险',
      terms: ['原价', '专柜价', '全网最低'],
      patterns: ['(原价|专柜价)\\s*\\d+'],
      note: '价格锚点必须与直播间一致；活动未确认不得写具体价格。' }
  ];

  var ACTIVITY_NUMBER_RE = '(\\d+(?:\\.\\d+)?)\\s*(元|块|折|ml|毫升|g|克|件|瓶|支|小时|天|分钟|分钟|号|色|套|份|赠|送)';
  var ACTIVITY_NUMBER_PATTERN = '\\d+(?:\\.\\d+)?\\s*(?:元|块|折|ml|毫升|g|克|件|瓶|支|小时|天|分钟|秒|号|色|套|份)';

  var DISCLAIMERS = [
    '本脚本为内容侧创作建议，不承诺播放量、进房量、成交或 GMV，效果以实际投放为准。',
    '脚本中的价格/赠品/开播时间如未标注“已确认”，发布前必须与直播间核对，避免价格误导。',
    '不得使用绝对化用语、医疗功效或效果保证类表述；合规检查结果仅供商家自查参考。',
    '不露脸/无素材等替代方案仅调整拍摄方式，不改变产品事实；产品功效描述以品牌官方资料为准。'
  ];

  var TONES = {
    seller: '像我这样跟姐妹聊天，短句、口语、别念稿',
    pro: '专业但不端着，先结论后理由，少形容词多证据',
    warm: '温柔一点，多用“你可以/我建议”，减少命令句'
  };

  /* ------------------------------------------------------------- 模板数据 */
  var TEMPLATES = [];
  function T(id, kind, o) {
    var item = {
      id: id, kind: kind,
      forms: o.forms || ['*'], intents: o.intents || ['*'], goals: o.goals || ['*'],
      categories: o.categories || ['*'],
      text: o.text, visual: o.visual || '', vsteps: o.vsteps || [],
      subtitle: o.subtitle || '', strength: o.strength || 2, priority: o.priority || 3,
      needs: o.needs || [], avoids: o.avoids || [], numeric: !!o.numeric,
      simple: !!o.simple, tags: o.tags || [],
      conditions: o.conditions || '通用（无特殊限制）', source: o.source || 'playbook'
    };
    TEMPLATES.push(item);
    return item;
  }

  /* ============================== 钩子 S1 ============================== */
  T('H-K1-01', 'hook', {
    forms: ['K1'], goals: ['enter_room', 'preheat'], strength: 3, priority: 5,
    text: '为了这次直播间的机制，{product}我先把话说明白——{audience}先别划走。',
    visual: '人物正对镜头，手持产品举起，背景干净',
    subtitle: '先别划走',
    conditions: '活动已确认，有直播机制', source: 'playbook#S1 优惠稀缺前置'
  });
  T('H-K1-02', 'hook', {
    forms: ['K1'], goals: ['enter_room', 'add_cart'], strength: 3, priority: 4,
    text: '{audience}别急着买，今天的机制和平时不一样，{product}我先给你看值不值。',
    visual: '产品+手部动作，镜头轻推近',
    subtitle: '机制不一样',
    conditions: '有活动但未确认细节时也可用（不写数字）', source: 'playbook#S1'
  });
  T('H-K1-03', 'hook', {
    forms: ['K1'], categories: ['foundation'], strength: 2, priority: 4,
    text: '预算有限又想底妆体面？{product}今天的到手机制，{audience}听完再决定。',
    visual: '把产品放桌上，旁边放价格/机制贴片所需的留白',
    subtitle: '预算有限看这条',
    conditions: '粉底液品类 + 活动已确认', source: 'playbook#S1'
  });
  T('H-K1-04', 'hook', {
    forms: ['K1'], strength: 2, priority: 3, simple: true,
    text: '{audience}先别急着下单——{product}到底值不值，我按真实体验讲清楚。',
    visual: '人物对镜头说话，产品放画面 1/3',
    subtitle: '先别急着下单',
    conditions: '活动未确认时最稳的机制型钩子（不写数字）', source: 'playbook#S1'
  });
  T('H-K2-01', 'hook', {
    forms: ['K2'], strength: 3, priority: 5,
    text: '{audience}如果{pain}，这条视频一定要看完——{product}我现场试给你看。',
    visual: '首帧给问题特写（卡粉/斑驳局部），0.5 秒后切人物开口',
    vsteps: ['问题局部特写（卡粉/斑驳）', '人物正对镜头开口'],
    subtitle: '卡粉斑驳看这条',
    conditions: '有具体人群与问题', source: 'playbook#S1 痛点直击+效果展示'
  });
  T('H-K2-02', 'hook', {
    forms: ['K2'], strength: 3, priority: 5,
    text: '同样带妆一整天，为什么别人不脱妆？今天用{product}给你看对比。',
    visual: '左右分屏或手持两张对比图晃一下，再切人物',
    vsteps: ['左右对比画面一闪', '人物手持产品开口'],
    subtitle: '为什么别人不脱妆',
    conditions: '有对比演示能力', source: 'playbook#S1 悬念反转+效果'
  });
  T('H-K2-03', 'hook', {
    forms: ['K2'], categories: ['foundation', 'cushion'], strength: 2, priority: 4,
    text: '{audience}底妆总卡粉？先看{product}上脸效果，再决定要不要买。',
    visual: '产品上脸的特写（半脸/局部）直接给结果',
    subtitle: '先看效果再决定',
    conditions: '可拍上脸/局部对比', source: 'playbook#S1'
  });
  T('H-K2-04', 'hook', {
    forms: ['K2'], strength: 2, priority: 3, tags: ['no_face_safe', 'simple'],
    text: '不露脸也能看效果——{product}手背试色加脸颊局部特写，{audience}看完再买。',
    visual: '只拍手部与脸颊局部，不露全脸',
    subtitle: '不露脸看效果',
    conditions: '不露脸/只有手机', source: 'playbook#S1 + M7 约束替代'
  });
  T('H-K3-01', 'hook', {
    forms: ['K3'], strength: 2, priority: 5,
    text: '{audience}底妆卡粉浮粉的，30 秒教你{product}正确上法，最后一步很多人做错。',
    visual: '化妆台上产品与工具摆好，人物手部入画开始演示',
    subtitle: '最后一步很多人错',
    conditions: '教程型内容，能拍步骤', source: 'playbook#S1 + K3 教程演示'
  });
  T('H-K3-02', 'hook', {
    forms: ['K3'], strength: 2, priority: 4,
    text: '手残党也能学会——{product}三步上好底妆，{audience}跟着做。',
    visual: '三个步骤大字卡依次闪现，手部动作同框',
    subtitle: '三步上好底妆',
    conditions: '有上妆步骤可演示', source: 'playbook#S1'
  });
  T('H-K3-03', 'hook', {
    forms: ['K3'], categories: ['powder', 'primer'], strength: 2, priority: 4,
    text: '{audience}定妆总翻车？{category}的用法我拆成三步讲给你听。',
    visual: '产品+工具摆盘，第一步动作给特写',
    subtitle: '定妆三步法',
    conditions: '散粉/妆前品类', source: 'playbook#S1'
  });
  T('H-K3-04', 'hook', {
    forms: ['K3'], strength: 2, priority: 3,
    text: '先看结论：{product}这样用，底妆更服帖，方法比产品更重要。',
    visual: '结论大字幕 + 产品特写',
    subtitle: '方法比产品重要',
    conditions: '教程/干货型', source: 'playbook#S1 K3 结论前置'
  });
  T('H-K4-01', 'hook', {
    forms: ['K4'], strength: 3, priority: 4, needs: ['face'],
    text: '约会前 10 分钟，{audience}最怕底妆卡了、斑驳了——{product}我试过了。',
    visual: '剧情场景：镜子前匆忙化妆，人物表情焦虑后放松',
    subtitle: '约会前最怕什么',
    conditions: '真人出镜 + 可演小剧情', source: 'playbook#S1 剧情场景'
  });
  T('H-K4-02', 'hook', {
    forms: ['K4'], strength: 2, priority: 3, needs: ['face'],
    text: '同事问我今天底妆怎么这么干净，其实我只用了{product}。',
    visual: '办公室/居家场景，人物自然说话',
    subtitle: '其实只用了它',
    conditions: '真人出镜 + 场景', source: 'playbook#S1 剧情场景'
  });
  T('H-K4-03', 'hook', {
    forms: ['K4'], strength: 2, priority: 3, needs: ['face'],
    text: '化妆台前纠结半小时，{audience}是不是也这样？{product}让我少走弯路。',
    visual: '化妆台前拿起又放下，最后选定产品',
    subtitle: '别再纠结半小时',
    conditions: '真人出镜 + 化妆台场景', source: 'playbook#S1'
  });
  T('H-K4-04', 'hook', {
    forms: ['K4'], strength: 2, priority: 2, tags: ['no_face_safe', 'simple'],
    text: '镜头不用露脸也能讲故事——{product}手部上妆全过程，看完你就懂。',
    visual: '只拍手部与桌面，故事靠字幕推进',
    subtitle: '不露脸也能讲',
    conditions: '不露脸剧情替代', source: 'playbook#S1 + M7 替代'
  });
  T('H-K5-01', 'hook', {
    forms: ['K5'], strength: 3, priority: 4, needs: ['face', 'self_use'],
    text: '这条{product}我自用了一段时间，身边姐妹都被我种草——今天把真实感受讲给你听。',
    visual: '人物居家环境自然开聊，产品在手边',
    subtitle: '自用真实感受',
    conditions: '真人出镜 + 真实自用', source: 'playbook#S1 真人体验背书'
  });
  T('H-K5-02', 'hook', {
    forms: ['K5'], strength: 2, priority: 4, needs: ['face'],
    text: '{audience}问我{product}到底好不好用，我拿自己脸试了，实话实说。',
    visual: '人物正对镜头，产品举起，表情自然',
    subtitle: '实话实说',
    conditions: '真人出镜', source: 'playbook#S1'
  });
  T('H-K5-03', 'hook', {
    forms: ['K5'], strength: 2, priority: 3, needs: ['face'],
    text: '用了一段时间才敢推荐：{product}适合谁、不适合谁，我一次讲清楚。',
    visual: '人物坐着聊天式口播，画面有生活感',
    subtitle: '适合谁不适合谁',
    conditions: '真人出镜 + 使用经历', source: 'playbook#S1'
  });
  T('H-K5-04', 'hook', {
    forms: ['K5'], strength: 2, priority: 3, needs: ['face'],
    text: '我不是专业博主，只是{audience}之一——{product}好不好用，站在你的角度说。',
    visual: '生活化场景，人物近景口播',
    subtitle: '站在你的角度说',
    conditions: '真人出镜，普通人设', source: 'playbook#S1'
  });
  T('H-K6-01', 'hook', {
    forms: ['K6'], strength: 3, priority: 4, simple: true,
    text: '{audience}·{pain} → 看这条',
    visual: '大字幕卡：人群+问题+箭头，纯画面无口播',
    subtitle: '卡粉斑驳看这条',
    conditions: '无口播/纯画面（K6），用大字幕代替口播', source: 'playbook#S1 + K6'
  });
  T('H-K6-02', 'hook', {
    forms: ['K6'], strength: 2, priority: 3, simple: true,
    text: '3 秒看懂：底妆卡粉的 3 个原因',
    visual: '快速剪辑三个问题画面，各配 1 行字幕',
    subtitle: '卡粉的 3 个原因',
    conditions: '纯画面/字幕型', source: 'playbook#S1'
  });
  T('H-K6-03', 'hook', {
    forms: ['K6'], strength: 3, priority: 4, needs: ['face'],
    text: '左脸 vs 右脸，差别一眼看穿',
    visual: '左右分屏对比画面直接开场，无口播',
    subtitle: '左脸 vs 右脸',
    conditions: '有对比画面、纯视觉开场', source: 'playbook#S1'
  });
  T('H-K6-04', 'hook', {
    forms: ['K6'], strength: 2, priority: 3, tags: ['no_face_safe'],
    text: '不露脸，只看效果',
    visual: '产品与局部特写快切，字幕推进',
    subtitle: '不露脸只看效果',
    conditions: '纯画面 + 不露脸', source: 'playbook#S1'
  });
  T('H-NM-01', 'hook', {
    forms: ['*'], strength: 2, priority: 3, simple: true, tags: ['no_material_safe'],
    text: '{audience}先别急着买——{product}我用官方资料加自己实拍，把该看的都给你看。',
    visual: '产品静物+官方资料截图，后期字幕补信息',
    subtitle: '该看的都给你看',
    conditions: '无素材/素材受限', source: 'M4 暂无替代方案'
  });
  T('H-PH-01', 'hook', {
    forms: ['*'], strength: 2, priority: 3, simple: true, tags: ['phone_safe'],
    text: '一部手机就能拍：{product}到底值不值，{audience}看这三点。',
    visual: '手机固定支架视角，产品与手部入画',
    subtitle: '一部手机就能拍',
    conditions: '只有手机/不能外拍', source: 'M7 拍摄条件替代'
  });

  /* ============================ 产品与利益 S2 ============================ */
  T('PR-01', 'product', {
    text: '{product}主打的就是{point}，{audience}最在意的{pain}，它正好对症。',
    visual: '手持产品展示正面，手指点一下包装关键信息',
    subtitle: '主打{point}',
    strength: 2, priority: 5, conditions: '有明确卖点', source: 'playbook#S2'
  });
  T('PR-02', 'product', {
    text: '先讲适合谁：{audience}，尤其是{pain}的，{product}可以重点看看。',
    visual: '产品与人群字幕同框，镜头缓慢推近',
    subtitle: '先讲适合谁',
    strength: 2, priority: 4, conditions: '有人群与问题信息', source: 'playbook#S2'
  });
  T('PR-03', 'product', {
    text: '{product}的{point}不是喊口号——接下来我直接用画面证明给你看。',
    visual: '产品特写后镜头转向演示区，做承接',
    subtitle: '直接看画面',
    strength: 2, priority: 4, conditions: '后面有证明段', source: 'playbook#S2'
  });
  T('PR-04', 'product', {
    text: '它更适合{scene}：上妆快、后续不折腾，{audience}日常够用。',
    visual: '生活/通勤场景中产品使用画面',
    subtitle: '{scene}够用',
    strength: 2, priority: 3, conditions: '有使用场景', source: 'playbook#S2'
  });
  T('PR-05', 'product', {
    text: '{product}这次我重点讲一个卖点：{point}。其他优点一句话带过。',
    visual: '产品居中，字幕突出唯一主卖点',
    subtitle: '只讲一个卖点',
    strength: 2, priority: 4, conditions: '卖点可聚焦', source: 'playbook#S2 卖点聚焦'
  });
  T('PR-06', 'product', {
    text: '买底妆先看两点：服帖和持妆，{product}在这两点上，我给它打高分。',
    visual: '产品放在手背/面部旁做对照',
    subtitle: '服帖和持妆',
    strength: 2, priority: 4, conditions: '通用', source: 'playbook#S2'
  });
  T('PR-F1', 'product', {
    categories: ['foundation'],
    text: '{product}的质地是{point}，推开顺滑，{audience}上脸不厚重。',
    visual: '手背挤出粉底液，手指推开给质地特写',
    subtitle: '推开顺滑不厚重',
    strength: 2, priority: 4, conditions: '粉底液 + 可拍质地', source: 'playbook#S2'
  });
  T('PR-F2', 'product', {
    categories: ['foundation'], needs: ['shade'],
    text: '{product}遮瑕力中等偏上，痘印能压住，{shade}这个色号更适合黄黑皮。',
    visual: '色号卡或瓶身特写 + 上脸局部对比',
    subtitle: '{shade}适合黄黑皮',
    strength: 2, priority: 4, conditions: '有色号信息', source: 'playbook#S2 色号适配'
  });
  T('PR-F3', 'product', {
    categories: ['foundation'],
    text: '粉底液最怕暗沉，{product}的{point}我先记一分，后面实测验证。',
    visual: '产品特写，字幕打问号引出后面测试',
    subtitle: '后面实测验证',
    strength: 2, priority: 4, conditions: '粉底液 + 有实测段', source: 'playbook#S2'
  });
  T('PR-C1', 'product', {
    categories: ['cushion'],
    text: '{product}一拍就服帖，补妆不用整脸重来，{audience}通勤很省事。',
    visual: '粉扑蘸取、按压手背演示',
    subtitle: '补妆不用重来',
    strength: 2, priority: 4, conditions: '气垫品类', source: 'playbook#S2'
  });
  T('PR-C2', 'product', {
    categories: ['cushion'], needs: ['shade'],
    text: '{product}自带粉扑，{point}，{shade}色号日常不假白。',
    visual: '打开气垫展示粉扑与镜面，按压取粉特写',
    subtitle: '日常不假白',
    strength: 2, priority: 4, conditions: '色号信息齐全', source: 'playbook#S2'
  });
  T('PR-C3', 'product', {
    categories: ['cushion'],
    text: '气垫最怕浮粉卡纹，{product}的{point}我现场试给你看。',
    visual: '半脸拍打上妆过程，镜头稳住',
    subtitle: '现场试给你看',
    strength: 2, priority: 4, conditions: '可拍上脸/局部', source: 'playbook#S2'
  });
  T('PR-P1', 'product', {
    categories: ['powder'],
    text: '{product}粉质细，扑上去是磨皮感，不是假白。',
    visual: '粉扑取粉后手背按压，展示粉质颗粒',
    subtitle: '磨皮感不假白',
    strength: 2, priority: 4, conditions: '散粉品类', source: 'playbook#S2'
  });
  T('PR-P2', 'product', {
    categories: ['powder'],
    text: '{product}主打{point}，出油多的{audience}重点看这一段。',
    visual: 'T 区定妆动作特写',
    subtitle: '出油多重点看',
    strength: 2, priority: 4, conditions: '散粉 + 油皮人群', source: 'playbook#S2'
  });
  T('PR-P3', 'product', {
    categories: ['powder'],
    text: '定妆散粉选不对会卡粉，{product}我用下来{point}。',
    visual: '产品与粉扑摆盘，展示使用手法',
    subtitle: '选错散粉会卡粉',
    strength: 2, priority: 3, conditions: '散粉品类', source: 'playbook#S2'
  });
  T('PR-R1', 'product', {
    categories: ['primer'],
    text: '{product}是妆前打底，{point}，后续粉底更不容易搓泥。',
    visual: '挤出妆前乳在手背推开，展示延展性',
    subtitle: '后续不易搓泥',
    strength: 2, priority: 4, conditions: '妆前品类', source: 'playbook#S2'
  });
  T('PR-R2', 'product', {
    categories: ['primer'],
    text: '{audience}底妆总卡纹，先检查妆前——{product}的质地很关键。',
    visual: '鼻翼/眼下局部特写，指一下卡纹位置',
    subtitle: '先检查妆前',
    strength: 2, priority: 4, conditions: '妆前品类', source: 'playbook#S2'
  });
  T('PR-R3', 'product', {
    categories: ['primer'],
    text: '{product}填平毛孔的效果我现场演示，{audience}看仔细。',
    visual: '毛孔区域特写，前后对比镜头准备',
    subtitle: '毛孔特写看仔细',
    strength: 2, priority: 4, conditions: '妆前 + 可拍局部', source: 'playbook#S2'
  });

  /* ============================== 证明 S3/S4 ============================== */
  T('PF-F1', 'proof', {
    categories: ['foundation'], needs: ['face'], avoids: ['no_face'],
    text: '先看半边脸对比：左边没用，右边用了{product}，{audience}自己看差别。',
    visual: '同光线同角度，左脸/右脸分屏或先后切换',
    vsteps: ['左脸素颜特写', '右脸上妆后同角度特写', '两侧分屏停留 1.5 秒'],
    subtitle: '半边脸对比',
    strength: 3, priority: 5, conditions: '可拍真人半脸对比', source: 'playbook#S2 上脸/实测'
  });
  T('PF-F2', 'proof', {
    categories: ['foundation'], needs: ['face', 'test'], avoids: ['short_test'],
    text: '纸巾按一下、喷点水——{product}持妆表现我现场测，不剪辑。',
    visual: '纸巾按压面颊、喷壶喷水，展示妆面完整度',
    vsteps: ['纸巾按压取证据', '喷水后展示妆面'],
    subtitle: '现场测不剪辑',
    strength: 3, priority: 5, conditions: '可做短时持妆测试', source: 'playbook#S2'
  });
  T('PF-F3', 'proof', {
    categories: ['foundation'], needs: ['shade', 'face'], avoids: ['no_face'],
    text: '{shade}上脸试色：白皮、自然皮分别适合谁，{audience}对号入座。',
    visual: '手臂或脸颊试色，色号并排对比',
    subtitle: '对号入座选色',
    strength: 2, priority: 4, conditions: '有色号卡/试色素材', source: 'playbook#S2 色号适配'
  });
  T('PF-F4', 'proof', {
    categories: ['foundation'], needs: ['ingredient'],
    text: '成分表我念给你听：{point}，对应的正是{pain}这个问题。',
    visual: '成分表/官方资料截图 + 产品特写，字幕划重点',
    subtitle: '成分对应问题',
    strength: 2, priority: 4, conditions: '有成分/官方资料（不许编造）', source: 'playbook#S2 成分技术'
  });
  T('PF-C1', 'proof', {
    categories: ['cushion'], needs: ['face'], avoids: ['no_face'],
    text: '只拍右脸：拍两下就匀，{product}的遮瑕和服帖度现场看。',
    visual: '半脸拍打上妆，遮瑕前后对比',
    vsteps: ['右脸素颜局部', '拍打上妆过程', '结果特写停留'],
    subtitle: '拍两下就匀',
    strength: 3, priority: 5, conditions: '可拍半脸', source: 'playbook#S2'
  });
  T('PF-C2', 'proof', {
    categories: ['cushion'], needs: ['face'], avoids: ['short_test', 'no_face'],
    text: '带妆半天后补一次，{product}补完不斑驳，我拍给你看。',
    visual: '带妆状态补妆，前后局部对比',
    subtitle: '补完不斑驳',
    strength: 3, priority: 4, conditions: '能拍补妆前后', source: 'playbook#S2'
  });
  T('PF-C3', 'proof', {
    categories: ['cushion'],
    text: '粉扑按压和直接涂抹，两种手法对比，{product}差别很大。',
    visual: '同一产品两种手法分屏对比',
    subtitle: '两种手法对比',
    strength: 2, priority: 4, conditions: '可拍手法对比', source: 'playbook#S2'
  });
  T('PF-C4', 'proof', {
    categories: ['cushion'], needs: ['shade', 'face'], avoids: ['no_face'],
    text: '{shade}色号上脸对比，{audience}别买错色。',
    visual: '不同色号半脸试色对比',
    subtitle: '别买错色号',
    strength: 2, priority: 4, conditions: '有色号信息', source: 'playbook#S2'
  });
  T('PF-P1', 'proof', {
    categories: ['powder'], needs: ['face'], avoids: ['no_face', 'short_test'],
    text: '出油最厉害的 T 区，用{product}定妆，过几个小时再看对比。',
    visual: 'T 区定妆 + 时间流逝字幕 + 后置对比',
    vsteps: ['T 区定妆动作', '几小时后同角度对比'],
    subtitle: 'T 区持妆对比',
    strength: 3, priority: 4, conditions: '能做间隔对比', source: 'playbook#S2'
  });
  T('PF-P2', 'proof', {
    categories: ['powder'], needs: ['hand'],
    text: '粉质细不细，看手指揉搓——{product}不结块、不飞粉。',
    visual: '手指取粉揉搓特写，慢动作展示',
    subtitle: '不结块不飞粉',
    strength: 2, priority: 4, conditions: '可拍粉质特写', source: 'playbook#S2'
  });
  T('PF-P3', 'proof', {
    categories: ['powder'], needs: ['face'], avoids: ['no_face'],
    text: '半脸定妆对比：定妆和不定妆，{product}的差别一眼看。',
    visual: '左右半脸分屏，一侧定妆一侧不定妆',
    subtitle: '半脸定妆对比',
    strength: 3, priority: 5, conditions: '可拍半脸', source: 'playbook#S2'
  });
  T('PF-P4', 'proof', {
    categories: ['powder'], needs: ['hand'],
    text: '{product}扑在纸巾上看油光，测试过程不剪辑。',
    visual: '纸巾/吸油纸按压展示，镜头固定',
    subtitle: '纸巾测试不剪辑',
    strength: 2, priority: 4, conditions: '有纸巾等简单道具', source: 'playbook#S2'
  });
  T('PF-R1', 'proof', {
    categories: ['primer'], needs: ['face'], avoids: ['no_face'],
    text: '同一瓶粉底，左边用{product}打底、右边不用，服帖度对比。',
    visual: '左右半脸两种打底方式，同角度对比',
    subtitle: '左右脸服帖对比',
    strength: 3, priority: 5, conditions: '可拍上脸对比', source: 'playbook#S2'
  });
  T('PF-R2', 'proof', {
    categories: ['primer'], needs: ['hand'],
    text: '搓泥测试：{product}叠涂两层会不会搓泥，现场演示。',
    visual: '手背叠涂、揉搓展示是否搓泥',
    subtitle: '搓泥测试现场',
    strength: 3, priority: 4, conditions: '可拍手部演示', source: 'playbook#S2'
  });
  T('PF-R3', 'proof', {
    categories: ['primer'], needs: ['face'], avoids: ['no_face'],
    text: '毛孔特写：用{product}前后对比，{audience}自己判断。',
    visual: '鼻翼/面颊毛孔局部前后对比',
    subtitle: '毛孔前后对比',
    strength: 3, priority: 4, conditions: '可拍局部毛孔', source: 'playbook#S2'
  });
  T('PF-R4', 'proof', {
    categories: ['primer'], needs: ['hand'],
    text: '{product}质地推开看延展性，一泵能推多大面积。',
    visual: '手背上一泵产品推开，字幕标出面积',
    subtitle: '质地延展性',
    strength: 2, priority: 4, conditions: '可拍质地演示', source: 'playbook#S2'
  });
  T('PF-S1', 'proof', {
    forms: ['*'], tags: ['no_face_safe', 'simple'],
    text: '不露脸，只拍手：{product}手背试色，再上脸局部对比。',
    visual: '手背试色 + 脸颊局部特写，不拍全脸',
    vsteps: ['手背挤出产品', '手指推开试色', '脸颊局部上妆对比'],
    subtitle: '手背试色看效果',
    strength: 2, priority: 5, conditions: '不露脸/只有手机', source: 'M7 约束替代 + playbook#S2'
  });
  T('PF-S2', 'proof', {
    forms: ['*'], simple: true, tags: ['no_material_safe'],
    text: '没有实测素材也不怕——{product}产品细节加官方资料，我逐条核对给你看。',
    visual: '产品静物多角度特写 + 官方资料截图',
    subtitle: '逐条核对给你看',
    strength: 2, priority: 4, conditions: '无素材/素材受限', source: 'M4 替代方案'
  });
  T('PF-S3', 'proof', {
    forms: ['*'], tags: ['phone_safe', 'simple'],
    text: '手机固定机位拍：{product}上手推开、纸巾按压，过程全记录。',
    visual: '手机支架视角，手部操作全程固定机位',
    subtitle: '过程全记录',
    strength: 2, priority: 4, conditions: '只有手机', source: 'M7 替代方案'
  });
  T('PF-S4', 'proof', {
    forms: ['*'], simple: true, tags: ['no_material_safe'],
    text: '只有产品图也能讲清：三个关键细节放大看，{audience}别被忽悠。',
    visual: '产品图局部放大，箭头标注三个细节',
    subtitle: '三个细节放大看',
    strength: 2, priority: 4, conditions: '无素材/只有产品图', source: 'M4 替代方案'
  });
  T('PF-S5', 'proof', {
    forms: ['*'], needs: ['shade'],
    text: '怕踩雷？先看这个：{product}适合的肤质和色号，我掰开揉碎说。',
    visual: '色号卡/肤质信息字幕同框',
    subtitle: '肤质色号说清楚',
    strength: 2, priority: 4, conditions: '有色号/肤质资料', source: 'playbook#S2 适配'
  });
  T('PF-S6', 'proof', {
    forms: ['*'], needs: ['ingredient'],
    text: '成分党看这里：{product}的核心成分和作用，我用大白话讲。',
    visual: '成分表截图 + 产品特写',
    subtitle: '成分党看这里',
    strength: 2, priority: 3, conditions: '有官方成分资料', source: 'playbook#S2'
  });
  T('PF-S7', 'proof', {
    forms: ['*'], tags: ['no_face_safe', 'simple'],
    text: '对比不一定要真人出镜：两张局部特写放一起，差别照样清楚。',
    visual: '两张局部图并排，后期箭头标注',
    subtitle: '两张图看差别',
    strength: 2, priority: 4, conditions: '不露脸/无对比素材', source: 'M7 替代方案'
  });
  T('PF-S8', 'proof', {
    forms: ['*'], tags: ['short_test_safe', 'simple'],
    text: '现场测不了太久？30 秒做个小测试：{product}上手效果先看为敬。',
    visual: '短平快小测试，固定机位一镜到底',
    subtitle: '30 秒小测试',
    strength: 2, priority: 4, conditions: '不能长时间测试', source: 'M7 限制替代'
  });

  /* ================================ 机制 S5 ================================ */
  T('MC-01', 'mechanism', {
    numeric: true, needs: ['price', 'gift'], strength: 3, priority: 5,
    text: '今天的机制：拍{product}，到手 {price}，还送{gifts}，{limit}。',
    visual: '产品与赠品摆一排，价格贴片弹出',
    subtitle: '到手 {price}',
    conditions: '活动已确认，价格/赠品/限制齐全', source: 'playbook#S3 赠品套装'
  });
  T('MC-02', 'mechanism', {
    numeric: true, needs: ['price', 'origin_price'], strength: 3, priority: 5,
    text: '平时 {origin_price}，今天直播间 {price}，{audience}自己算这笔账。',
    visual: '原价划掉、现价弹出的贴片动画',
    subtitle: '直播间价 {price}',
    conditions: '活动已确认且价格锚点真实', source: 'playbook#S3 价格锚点'
  });
  T('MC-03', 'mechanism', {
    numeric: true, needs: ['price', 'gift'], strength: 3, priority: 4,
    text: '{price} 带走{product}，再加{gifts}，相当于一次配齐。',
    visual: '产品+赠品平铺展示，逐件指向',
    subtitle: '一次配齐',
    conditions: '已确认套餐内容', source: 'playbook#S3 套装'
  });
  T('MC-04', 'mechanism', {
    numeric: true, needs: ['gift'], strength: 3, priority: 4,
    text: '除了正装，还多送{gifts}——{limit}，先到先得。',
    visual: '赠品逐件摆出，字幕标数量',
    subtitle: '多送{gifts}',
    conditions: '已确认赠品与限制', source: 'playbook#S3'
  });
  T('MC-05', 'mechanism', {
    numeric: true, needs: ['time', 'origin_price'], strength: 3, priority: 4,
    text: '这个机制只到{time}，过了恢复 {origin_price}。',
    visual: '倒计时贴片 + 产品画面',
    subtitle: '只到{time}',
    conditions: '已确认活动时间', source: 'playbook#S3 限时'
  });
  T('MC-06', 'mechanism', {
    strength: 2, priority: 3,
    text: '可以先拿试用装试色，按平台规则不满意可退——{product}敢这么卖是有底气的。',
    visual: '试用装/小样特写 + 平台规则字幕',
    subtitle: '先试再决定',
    conditions: '有试用/退货规则且真实', source: 'playbook#S3 试用保障'
  });
  T('MC-07', 'mechanism', {
    numeric: true, needs: ['price'], strength: 3, priority: 4,
    text: '算下来一瓶不到 {price}，{audience}日常用不心疼。',
    visual: '产品 + 折算字幕贴片',
    subtitle: '一瓶不到 {price}',
    conditions: '已确认折算口径', source: 'playbook#S3 容量折算'
  });
  T('MC-08', 'mechanism', {
    numeric: true, needs: ['price', 'gift'], strength: 3, priority: 5,
    text: '这个到手价只在直播间有，视频里下单没有{gifts}，别买错地方。',
    visual: '视频页面 vs 直播间入口对比贴片',
    subtitle: '只在直播间有效',
    conditions: '已确认专属机制', source: 'playbook#S3 专属'
  });
  T('MC-09', 'mechanism', {
    strength: 2, priority: 4, tags: ['no_activity_safe'],
    text: '今天直播间的具体机制，我以直播间为准——先记住{point}这个卖点。',
    visual: '人物对镜头说，产品在手中',
    subtitle: '机制以直播间为准',
    conditions: '活动未确认（不写数字）', source: 'M5 未定替代'
  });
  T('MC-10', 'mechanism', {
    strength: 2, priority: 4, tags: ['no_activity_safe'],
    text: '价格和赠品我不瞎说，进直播间看实时机制，合适再拍。',
    visual: '人物摊手自然表达 + 产品特写',
    subtitle: '看实时机制再拍',
    conditions: '活动未确认', source: 'M5 未定替代'
  });
  T('MC-11', 'mechanism', {
    strength: 2, priority: 4, tags: ['no_activity_safe'],
    text: '视频里先不报数字，活动还没最终确认；{product}值不值，看前面的效果。',
    visual: '回切证明段画面 + 字幕提示',
    subtitle: '不报数字看效果',
    conditions: '活动未确认', source: 'M5 未定替代'
  });
  T('MC-12', 'mechanism', {
    strength: 2, priority: 3, tags: ['no_activity_safe'],
    text: '有活动我会在直播间说清楚，视频里只讲产品，不玩虚的。',
    visual: '人物正对镜头，产品放桌上',
    subtitle: '只讲产品不玩虚的',
    conditions: '活动未确认', source: 'M5 未定替代'
  });
  T('MC-13', 'mechanism', {
    strength: 2, priority: 4, goals: ['preheat'], tags: ['no_activity_safe'],
    text: '{live_time}开播，{product}的机制开播后公布，点预约别错过。',
    visual: '开播时间贴片 + 产品特写',
    subtitle: '{live_time}开播',
    conditions: '预告场景，开播时间明确', source: 'M6 预告'
  });
  T('MC-14', 'mechanism', {
    strength: 2, priority: 3, goals: ['add_cart'], tags: ['no_activity_safe'],
    text: '{product}已经挂在小黄车，拍下按页面机制来，直播间还会补赠品。',
    visual: '小黄车入口贴片 + 产品',
    subtitle: '小黄车已挂',
    conditions: '挂车场景（无直播/直播未定）', source: 'M6 + B1 意图'
  });

  /* ============================== 权益 S6 ============================== */
  T('RT-01', 'rights', {
    numeric: true, needs: ['time'], strength: 3, priority: 4,
    text: '直播间专属：报暗号「视频」再加一份小样，{special}。',
    visual: '暗号字幕贴片 + 直播间入口箭头',
    subtitle: '报「视频」加小样',
    conditions: '有直播间专属安排', source: 'playbook#S4 专属式'
  });
  T('RT-02', 'rights', {
    strength: 2, priority: 3,
    text: '保障说清楚：{limit}，有问题按平台规则退换，{audience}放心试。',
    visual: '售后规则字幕卡',
    subtitle: '按平台规则退换',
    conditions: '有真实售后规则', source: 'playbook#S3 保障'
  });
  T('RT-03', 'rights', {
    numeric: true, needs: ['time'], strength: 3, priority: 4,
    text: '限时福利只到{time}，{audience}别等明天。',
    visual: '倒计时贴片 + 手指标记',
    subtitle: '只到{time}',
    conditions: '已确认时间', source: 'playbook#S3 限时'
  });
  T('RT-04', 'rights', {
    strength: 2, priority: 3,
    text: '库存不多，卖完就恢复原机制，介意的早点来。',
    visual: '库存/数量贴片（真实数据才用）',
    subtitle: '卖完恢复原机制',
    conditions: '库存信息真实', source: 'playbook#S3 稀缺'
  });
  T('RT-05', 'rights', {
    strength: 2, priority: 4,
    text: '不知道怎么选？进直播间我按你的肤质和预算帮你挑，不用自己纠结。',
    visual: '人物对镜头，指向左下角',
    subtitle: '按肤质帮你挑',
    conditions: '通用（需直播承接）', source: 'playbook#S4 标准式'
  });
  T('RT-06', 'rights', {
    numeric: true, needs: ['price'], strength: 2, priority: 3,
    text: '先领券再拍更划算，券的数量有限，进直播间领。',
    visual: '优惠券贴片动画',
    subtitle: '先领券再拍',
    conditions: '有真实优惠券', source: 'playbook#S3'
  });
  T('RT-07', 'rights', {
    strength: 2, priority: 4, tags: ['no_activity_safe'],
    text: '福利以直播间实时为准，我不在视频里承诺价格。',
    visual: '字幕卡 + 直播间入口',
    subtitle: '福利以直播间为准',
    conditions: '活动未确认', source: 'M5 未定替代'
  });
  T('RT-08', 'rights', {
    strength: 3, priority: 4, goals: ['preheat'], tags: ['no_activity_safe'],
    text: '提前点关注加预约，开播会提醒你，福利第一时间知道。',
    visual: '关注+预约按钮贴片演示',
    subtitle: '点关注加预约',
    conditions: '预告/未定场景', source: 'playbook#S4 预约式'
  });

  /* ============================== 人群 S7 ============================== */
  T('AU-01', 'audience', {
    strength: 2, priority: 5,
    text: '谁适合：{audience}，特别是{pain}的；谁不适合：想要厚重遮瑕的可以再想想。',
    visual: '左右对照字幕 + 人物口播',
    subtitle: '谁适合谁不适合',
    conditions: '有人群与问题信息', source: 'playbook#S2 适配'
  });
  T('AU-02', 'audience', {
    strength: 2, priority: 4, needs: ['shade'],
    text: '选色提醒：{shade}；拿不准就把肤色发在直播间，我帮你看。',
    visual: '色号卡特写 + 直播间引导',
    subtitle: '拿不准进直播间',
    conditions: '有色号信息', source: 'playbook#S2 色号适配'
  });
  T('AU-03', 'audience', {
    strength: 2, priority: 4,
    text: '油皮看持妆，干皮看滋润——{product}更偏{audience}，按需求选。',
    visual: '肤质对照字幕卡',
    subtitle: '按肤质选',
    conditions: '有人群/肤质信息', source: 'playbook#S2'
  });
  T('AU-04', 'audience', {
    strength: 2, priority: 3,
    text: '通勤党、学生党都适用，{scene}用它不折腾。',
    visual: '生活化使用场景 B-roll',
    subtitle: '通勤学生党适用',
    conditions: '有场景信息', source: 'playbook#S2'
  });
  T('AU-05', 'audience', {
    strength: 2, priority: 3,
    text: '新手别怕，{product}上手难度低，少量多次就行。',
    visual: '手部演示少量取用',
    subtitle: '新手少量多次',
    conditions: '通用', source: 'playbook#S2'
  });
  T('AU-06', 'audience', {
    strength: 2, priority: 3,
    text: '如果你还在观望，先进直播间看别人上脸再决定，不着急下单。',
    visual: '直播间画面/入口箭头',
    subtitle: '看别人上脸再决定',
    conditions: '需直播承接', source: 'playbook#S4'
  });
  T('AU-07', 'audience', {
    strength: 2, priority: 3,
    text: '预算有限的{audience}，先看{point}是否符合你的需求。',
    visual: '卖点字幕卡',
    subtitle: '预算有限看这',
    conditions: '有卖点信息', source: 'playbook#S2'
  });
  T('AU-08', 'audience', {
    strength: 2, priority: 4,
    text: '买之前先确认：你主要想解决{pain}吗？是的话{product}值得试。',
    visual: '问题字幕 + 产品特写',
    subtitle: '先确认你的问题',
    conditions: '有人群问题信息', source: 'playbook#S7 顾虑回应'
  });

  /* ============================== 进房 CTA ============================== */
  T('CT-L1', 'cta', {
    strength: 3, priority: 5, tags: ['live'],
    text: '现在点左下角进直播间，{product}的机制正在讲，报「视频」还有小样。',
    visual: '人物手势指向左下角 + 直播间入口箭头贴片',
    subtitle: '点左下角进直播间',
    conditions: '直播中 + 有专属暗号', source: 'playbook#S4 标准式'
  });
  T('CT-L2', 'cta', {
    strength: 3, priority: 5, tags: ['live', 'no_activity_safe'],
    text: '直播间正在上{product}，点左下角直接进，别在视频里下单买错。',
    visual: '产品 + 左下角箭头贴片',
    subtitle: '点左下角直接进',
    conditions: '直播中（无活动数字也可用）', source: 'playbook#S4 专属式'
  });
  T('CT-L3', 'cta', {
    strength: 3, priority: 5, tags: ['live'],
    text: '想看真实上脸？点左下角进直播间，我现场给你试。',
    visual: '手指向左下角，画面切直播间预览',
    subtitle: '直播间现场试',
    conditions: '直播中 + 可现场演示', source: 'playbook#S4'
  });
  T('CT-L4', 'cta', {
    strength: 3, priority: 4, tags: ['live'],
    text: '{audience}，点左下角进直播间，我按你的肤质帮你选色号。',
    visual: '人物口播 + 肤色/色号贴片',
    subtitle: '帮你选色号',
    conditions: '直播中 + 有色号信息', source: 'playbook#S4 专属式'
  });
  T('CT-L5', 'cta', {
    strength: 2, priority: 4, tags: ['live', 'no_activity_safe'],
    text: '现在进直播间，机制、库存、赠品一次看清，不合适再退出来也行。',
    visual: '直播间入口贴片 + 产品',
    subtitle: '一次看清再决定',
    conditions: '直播中（未确认活动也可用）', source: 'playbook#S4'
  });
  T('CT-L6', 'cta', {
    strength: 3, priority: 4, tags: ['live'],
    text: '点左下角进直播间，正在讲{point}，错过这波等下次。',
    visual: '卖点字幕 + 左下角箭头',
    subtitle: '正在讲{point}',
    conditions: '直播中 + 有卖点', source: 'playbook#S4 三件套'
  });
  T('CT-S1', 'cta', {
    strength: 3, priority: 5, goals: ['enter_room', 'preheat'], tags: ['preheat'],
    text: '{live_time}开播，点关注加预约，开播第一时间提醒你。',
    visual: '开播时间贴片 + 预约按钮演示',
    subtitle: '{live_time}开播',
    conditions: '预告场次且时间明确', source: 'playbook#S4 预约式'
  });
  T('CT-S2', 'cta', {
    strength: 3, priority: 4, goals: ['enter_room', 'preheat'], tags: ['preheat'],
    text: '直播见：点预约，{product}的机制和试色，开播后现场做。',
    visual: '时间/预约贴片 + 产品特写',
    subtitle: '点预约别错过',
    conditions: '预告场次', source: 'playbook#S4 预约式'
  });
  T('CT-S3', 'cta', {
    strength: 3, priority: 4, goals: ['enter_room', 'preheat'], tags: ['preheat'],
    text: '{live_time}我在直播间，{audience}进来按肤质选，不用自己猜。',
    visual: '人物口播 + 时间贴片',
    subtitle: '{live_time}直播间见',
    conditions: '预告场次 + 时间明确', source: 'playbook#S4'
  });
  T('CT-S4', 'cta', {
    strength: 2, priority: 3, goals: ['enter_room', 'preheat'], tags: ['preheat', 'no_activity_safe'],
    text: '先点预约，开播前会提醒；{product}的试色，直播里做。',
    visual: '预约按钮 + 产品特写',
    subtitle: '先点预约',
    conditions: '预告场次', source: 'playbook#S4'
  });
  T('CT-S5', 'cta', {
    strength: 3, priority: 4, goals: ['enter_room', 'preheat'], tags: ['preheat'],
    text: '预告一下：{live_time}直播拆解{product}，点预约别错过。',
    visual: '直播封面 + 时间贴片',
    subtitle: '{live_time}直播拆解',
    conditions: '预告场次 + 时间明确', source: 'playbook#S4'
  });
  T('CT-S6', 'cta', {
    strength: 2, priority: 3, goals: ['enter_room', 'preheat'], tags: ['preheat', 'no_activity_safe'],
    text: '把开播时间记一下：{live_time}，直播间见，福利现场说。',
    visual: '时间贴片 + 直播间入口',
    subtitle: '{live_time}直播见',
    conditions: '预告场次', source: 'playbook#S4'
  });
  T('CT-U1', 'cta', {
    strength: 2, priority: 4, tags: ['undetermined', 'no_activity_safe'],
    text: '点左下角进直播间，具体机制以直播间为准，合适再拍。',
    visual: '左下角箭头贴片 + 产品',
    subtitle: '进直播间看实时机制',
    conditions: '直播状态未定', source: 'playbook#S4 未定通用'
  });
  T('CT-U2', 'cta', {
    strength: 2, priority: 4, tags: ['undetermined', 'no_activity_safe'],
    text: '想了解更多，点左下角进直播间，我按你的情况讲清楚。',
    visual: '人物指向左下角',
    subtitle: '进直播间问清楚',
    conditions: '直播状态未定', source: 'playbook#S4 未定通用'
  });
  T('CT-U3', 'cta', {
    strength: 2, priority: 4, tags: ['undetermined', 'no_activity_safe'],
    text: '视频先看到这，细节和实时机制在直播间，点进去看看再决定。',
    visual: '直播间入口预览 + 箭头',
    subtitle: '点进去再决定',
    conditions: '直播状态未定', source: 'playbook#S4 未定通用'
  });
  T('CT-U4', 'cta', {
    strength: 2, priority: 3, tags: ['undetermined', 'no_activity_safe'],
    text: '关注一下，开播会提醒你；{product}的问题，直播间随便问。',
    visual: '关注按钮 + 产品特写',
    subtitle: '关注等开播',
    conditions: '未定/预告皆可', source: 'playbook#S4 二次触达'
  });
  T('CT-U5', 'cta', {
    strength: 2, priority: 3, tags: ['undetermined', 'no_activity_safe'],
    text: '点左下角进直播间，价格和赠品我现场报，不在这里瞎说。',
    visual: '人物指向左下角 + 字幕',
    subtitle: '价格现场报',
    conditions: '直播状态未定（活动未确认）', source: 'playbook#S4 未定通用'
  });
  T('CT-U6', 'cta', {
    strength: 2, priority: 4, tags: ['undetermined', 'no_activity_safe'],
    text: '别急着下单，进直播间看完再买，我帮你避坑。',
    visual: '人物口播 + 左下角箭头',
    subtitle: '看完再买不踩坑',
    conditions: '直播状态未定', source: 'playbook#S4 未定通用'
  });

  /* --------------------------------------------------------- 拍摄前建议池 */
  /* predicted.advice 的数据源（brief_bridge_spec §2.5）：引擎按条件筛选后从 gaps 排序，
     至少 5 条、方向性区间、不承诺效果。condition 供 JS/Python 同构筛选。 */
  var ADVICE_POOL = [
    { id: 'SA-hook-01', dims: ['hook'], priority: 'P0', stage: 'S1', condition: 'always', title: '前 3 秒再具体一点',
      plain: '开头如果只报产品名，刷到的人不知道“跟我有什么关系”。',
      basis: 'S1 钩子规则：人群 + 具体问题/利益 + 强相关画面',
      fix: '首句按“人群 + 问题/利益”改写，前 3 秒给问题特写或结果画面。',
      rewrite: '{audience}如果{pain}，这条一定看完——{product}我现场试给你看。',
      why: '人群点名 + 具体问题能让对的人停下来，减少无效流量；导流看的是“对的人进房”。',
      gain: '+3~6 分（方向性区间，低-中置信）', confidence: '低-中', library_ref: 'dim:D-B / playbook#S1' },
    { id: 'SA-proof-02', dims: ['proof'], priority: 'P0', stage: 'S3', condition: 'proof',
      title: '补一个“可验证的证明时刻”',
      plain: '只说“好用”不够，观众要看到画面证据。',
      basis: 'F2 证明力：上脸/对比/测试三类叠加时证明力最强',
      fix: 'S3 加 5–8 秒演示：半边脸对比、纸巾按压或喷水测试，口播点名“现在看这里”。',
      rewrite: '先看半边脸对比：左边没用、右边用了{product}，你们自己看差别。',
      why: '可验证证据提升说服力；没有画面证据的卖点宁可删掉。',
      gain: '+4~8 分（方向性区间，低-中置信）', confidence: '低-中', library_ref: 'dim:D-B / playbook#S2' },
    { id: 'SA-mech-03', dims: ['mechanism'], priority: 'P0', stage: 'S4', condition: 'mechanism',
      title: '活动信息先确认，再决定写不写数字',
      plain: '活动没确认就写价格/赠品/时间，容易价格误导，发布后改起来更麻烦。',
      basis: '合规规则 + F3 机制力：机制必须真实可核对',
      fix: '先与直播间确认价格/赠品/时间/限制；未确认就用“以直播间实时为准”，确认后才写数字。',
      rewrite: '今天直播间的具体机制，以直播间为准——先把产品效果看清楚，合适再拍。',
      why: '机制真实是导流承接的前提；未确认数字会被平台判价格误导，也损害信任。',
      gain: '合规风险降低；机制力 +3~6 分（方向性）', confidence: '低-中', library_ref: 'playbook#S3 + M5' },
    { id: 'SA-cta-04', dims: ['cta'], priority: 'P0', stage: 'S4', condition: 'cta',
      title: '把进房指令说完整（三件套）',
      plain: '只说“喜欢可以看看”，观众不知道下一步做什么。',
      basis: 'S4 CTA 规则：机制一句 → 进房指令一句 → 时间/专属福利一句',
      fix: '结尾 3 秒改成明确指令：“点左下角进直播间 + 报视频 + 时间/专属”。',
      rewrite: '现在点左下角进直播间，报“视频”再送一份小样。',
      rewrite_scheduled: '{live_time}开播，点关注加预约，开播第一时间提醒你。',
      why: '优秀导流视频几乎都有“直接进房”指令 + 时间/专属紧迫感。',
      gain: '+3~6 分（方向性区间，低-中置信）', confidence: '低-中', library_ref: 'playbook#S4' },
    { id: 'SA-aud-05', dims: ['pain'], priority: 'P1', stage: 'S1/S2', condition: 'always',
      title: '人群与问题说具体，钩子才能点名',
      plain: '“姐妹们”太泛，刷到的人不知道你在跟谁说话。',
      basis: 'F1/F2：人群精准 + 问题具体，钩子与适配信息才成立',
      fix: '写出具体人群（黄黑皮/油皮/通勤党…）和最想解决的一个问题。',
      rewrite: '{audience}，{pain}的，这条视频一定要看完。',
      why: '越具体的人群描述越容易让目标用户对号入座，也更容易被算法推给对的人。',
      gain: '钩子/引流效率 +3~6 分（方向性）', confidence: '低-中', library_ref: 'dim:D-B / playbook#S1' },
    { id: 'SA-focus-06', dims: ['proof'], priority: 'P1', stage: 'S2/S3', condition: 'always',
      title: '一条只打一个主卖点',
      plain: '卖点堆太多，观众一个都记不住，画面也来不及证明。',
      basis: 'F2/F5：卖点聚焦 + 声画同步（口播卖点 0.5 秒内给证据）',
      fix: '只保留 1 个主卖点，其余一句话带过；主卖点必须在画面里被证明。',
      rewrite: '{product}这次我重点讲一个卖点：{point}，其他优点一句话带过。',
      why: '单点打透比全讲更有记忆点，也更容易让口播和画面同步。',
      gain: '证明力/结构 +2~5 分（方向性）', confidence: '低-中', library_ref: 'playbook#S6' },
    { id: 'SA-noface-07', dims: ['proof'], priority: 'P1', stage: 'S1-S4', condition: 'no_face',
      title: '不露脸的替代拍法',
      plain: '不想露脸也可以拍出证据，关键是把“看哪里”讲清楚。',
      basis: 'M7 拍摄条件替代方案：手部 / 局部 / 产品特写 + 字幕',
      fix: 'S1 产品特写代替真人；S3 拍手背试色+半脸局部；字幕承担人群/卖点/进房信息。',
      rewrite: '不露脸也能看效果——{product}手背试色加脸颊局部特写，看完再决定。',
      why: '证明力来自“看得见的证据”，不是必须露脸；局部特写同样能证明服帖/持妆。',
      gain: '画面力/证明力维持，避免素材不足拖垮内容', confidence: '中', library_ref: 'M7 + playbook#S5' },
    { id: 'SA-nomat-08', dims: ['proof'], priority: 'P1', stage: 'S3', condition: 'no_material',
      title: '无素材的替代拍法：3 个必备镜头先拍',
      plain: '没有现成素材也能开拍，先把 3 个关键镜头补上。',
      basis: 'M4 素材替代方案：产品特写 / 手部演示 / 半脸局部',
      fix: '优先拍：①产品多角度特写 ②手背试色/按压 ③半脸局部对比；剩下用字幕/贴片补信息。',
      rewrite: '只有产品图也能讲清：三个关键细节放大看，别被忽悠。',
      why: '3 个基础镜头即可覆盖“产品是什么、怎么用、效果如何”，先有内容再迭代。',
      gain: '解决素材阻塞；证明力从 0 到可用（方向性）', confidence: '中', library_ref: 'M4 + playbook#S2' },
    { id: 'SA-shade-09', dims: ['proof'], priority: 'P2', stage: 'S2/S7', condition: 'shade',
      title: '补色号/肤质适配，让人对号入座',
      plain: '用户最怕买错色号；给出“谁适合/谁不适合”能降低决策成本。',
      basis: 'F2 证明力：色号/肤质适配信息',
      fix: '补充色号对照（白皙/自然/健康）与肤质建议，拿不准的引导进直播间看实时试色。',
      rewrite: '选色提醒：{shade}；拿不准就把肤色发在直播间，我帮你看。',
      why: '适配信息减少“买错→退货/差评”，也提高进房后承接效率。',
      gain: '引流效率 +2~4 分（方向性）', confidence: '低-中', library_ref: 'dim:D-B / playbook#S2' },
    { id: 'SA-phone-10', dims: ['proof'], priority: 'P2', stage: '全片', condition: 'phone_only',
      title: '只有手机的拍摄要点',
      plain: '手机也能拍清楚：光线和稳定比设备更重要。',
      basis: 'M7 拍摄条件替代：靠窗自然光 + 固定机位',
      fix: '白天靠窗、正面柔光、背景干净；手机固定支架不手持；产品占画面 1/3 以上。',
      rewrite: '一部手机就能拍：到底值不值，看这三点。',
      why: '画面糊/暗会直接拉低画面力；稳定光源 + 固定机位是最低成本的提升。',
      gain: '画面力 +3~5 分（方向性）', confidence: '中', library_ref: 'playbook#S5 画面' }
  ];

  /* ------------------------------------------------------------- 工具函数 */
  function byId(id) {
    for (var i = 0; i < TEMPLATES.length; i++) { if (TEMPLATES[i].id === id) { return TEMPLATES[i]; } }
    return null;
  }
  function count(kind, filter) {
    var n = 0;
    for (var i = 0; i < TEMPLATES.length; i++) {
      var t = TEMPLATES[i];
      if (kind && t.kind !== kind) { continue; }
      if (filter && !filter(t)) { continue; }
      n++;
    }
    return n;
  }
  function stats() {
    var out = {
      version: VERSION, total: TEMPLATES.length,
      by_kind: {}, by_form: {}, by_category: {}, by_goal: {}, by_intent: {},
      constraint_safe: { no_face: 0, no_material: 0, phone_only: 0, no_outdoor: 0, short_test: 0, no_activity: 0 }
    };
    var kinds = ['hook', 'product', 'proof', 'mechanism', 'rights', 'audience', 'cta'];
    kinds.forEach(function (k) { out.by_kind[k] = 0; });
    var forms = ['K1', 'K2', 'K3', 'K4', 'K5', 'K6'];
    forms.forEach(function (f) { out.by_form[f] = 0; });
    var cats = ['foundation', 'cushion', 'powder', 'primer'];
    cats.forEach(function (c) { out.by_category[c] = 0; });
    var goals = ['enter_room', 'add_cart', 'preheat'];
    goals.forEach(function (g) { out.by_goal[g] = 0; });
    var intents = ['A', 'B1', 'B2'];
    intents.forEach(function (i) { out.by_intent[i] = 0; });

    function bump(bucket, keys) {
      (keys || []).forEach(function (k) { if (bucket[k] === undefined) { bucket[k] = 0; } bucket[k]++; });
    }
    TEMPLATES.forEach(function (t) {
      if (out.by_kind[t.kind] === undefined) { out.by_kind[t.kind] = 0; }
      out.by_kind[t.kind]++;
      if (t.forms[0] === '*') { out.by_form['*'] = (out.by_form['*'] || 0) + 1; forms.forEach(function (f) { out.by_form[f]++; }); }
      else { bump(out.by_form, t.forms); }
      if (t.categories[0] === '*') { cats.forEach(function (c) { out.by_category[c]++; }); }
      else { bump(out.by_category, t.categories); }
      if (t.goals[0] === '*') { goals.forEach(function (g) { out.by_goal[g]++; }); }
      else { bump(out.by_goal, t.goals); }
      if (t.intents[0] === '*') { intents.forEach(function (i) { out.by_intent[i]++; }); }
      else { bump(out.by_intent, t.intents); }
      if (t.avoids.indexOf('no_face') < 0 && t.needs.indexOf('face') < 0) { out.constraint_safe.no_face++; }
      if (t.tags.indexOf('no_material_safe') >= 0 || t.simple) { out.constraint_safe.no_material++; }
      if (t.tags.indexOf('phone_safe') >= 0 || t.simple) { out.constraint_safe.phone_only++; }
      if (t.avoids.indexOf('no_outdoor') < 0) { out.constraint_safe.no_outdoor++; }
      if (t.avoids.indexOf('short_test') < 0 && t.needs.indexOf('long_test') < 0) { out.constraint_safe.short_test++; }
      if (!t.numeric) { out.constraint_safe.no_activity++; }
    });
    return out;
  }

  return {
    schema_version: '1.0.0',
    version: VERSION,
    updated_at: UPDATED_AT,
    categories: CATEGORIES,
    materials: MATERIALS,
    structures: STRUCTURES,
    compliance_rules: COMPLIANCE_RULES,
    activity_number_re: ACTIVITY_NUMBER_RE,
    activity_number_pattern: ACTIVITY_NUMBER_PATTERN,
    disclaimers: DISCLAIMERS,
    tones: TONES,
    templates: TEMPLATES,
    advice_pool: ADVICE_POOL,
    byId: byId,
    count: count,
    stats: stats
  };
});
