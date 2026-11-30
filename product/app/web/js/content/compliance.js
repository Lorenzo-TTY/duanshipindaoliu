/* =============================================================================
   LIVEFLOW Quant Studio · content/compliance.js
   合规词表与文案检查（Round4 v1.0.0）
   -----------------------------------------------------------------------------
   用途：
   - 脚本工作台/台词编辑：保存前调用 COMPLIANCE.checkText(text, opts) 给替代说法；
   - 脚本生成：COMPLIANCE.checkScript(script, opts) 输出 script.compliance；
   - 量表/脚本文案：COMPLIANCE.checkText(...,{mode:'customer'}) 扫「内部词」；
   - 生成/文案 QA：COMPLIANCE.validate() + stats() 自检。
   规则类别：绝对化 / 夸大承诺 / 医疗功效 / 违规导流 / 价格与活动误导 / 慎用需证明 / 内部词（仅客户模式）。
   设计原则：
   1) 纯数据 + 纯函数（checkText/sanitizeText/checkScript 无副作用、无 DOM/网络依赖）；
   2) 不删除商家的原意：命中时给 reason + alternatives（可一键替换），block 级才阻止保存；
   3) 活动数字（价格/赠品/时间/件数）在 activityConfirmed=false 时一律按 block 处理，
      避免生成"未确认活动却写死数字"的合规风险；confirmed=true 时降为 caution/pass；
   4) 客户模式（mode:'customer'）额外检查内部词（模型/案例库/skill/熵权/PLS/权重矩阵等）。
   导出：window.COMPLIANCE（node require 兼容）。
   ========================================================================== */
(function (root, factory) {
  'use strict';
  var api = factory();
  root.COMPLIANCE = api;
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  var VERSION = '1.0.0';
  var UPDATED_AT = '2026-11-06';

  var SEVERITY_RANK = { pass: 0, caution: 1, block: 2 };

  var CATEGORIES = {
    absolute: { label: '绝对化用语', severity: 'block', tip: '《广告法》禁止"国家级/最高级/最佳"等绝对化用语。' },
    exaggeration: { label: '夸大承诺', severity: 'block', tip: '不能承诺具体效果/时效/永久性；可改成主观体验或条件性表述。' },
    medical: { label: '医疗功效', severity: 'block', tip: '化妆品不得宣称医疗作用（消炎/杀菌/祛痘/治疗等）。' },
    ban: { label: '违规导流', severity: 'block', tip: '不得引导站外交易/私下交易/诱导好评。' },
    price: { label: '价格与活动误导', severity: 'block', tip: '价格/赠品/限时等信息必须真实且已确认；未确认不得写具体数字。' },
    caution: { label: '慎用需证明', severity: 'caution', tip: '这类词需要资质/检测报告/授权支撑；没有依据时建议换说法。' },
    internal: { label: '内部词（客户模式）', severity: 'block', tip: '客户版不展示模型/案例库/skill 等内部信息，请换成业务说法。' }
  };

  /* ======================================================================
     规则表
     字段：
       id / category / severity（block|caution）
       term        字面词（中文精确匹配，大小写敏感）
       pattern     RegExp 字符串（复杂匹配，flags 默认 'g'）
       display     命中时展示的词
       reason      为什么不能这么说
       alternatives 替代说法（按推荐顺序）
       requiresConfirm: 'activity'  需要活动确认；未确认时按 block 处理
       confirmedSeverity: 'pass'|'caution'  已确认时的严重度（默认 pass）
       unconfirmedSeverity: 'block'|'caution'（默认 block）
       note        附加说明
     ====================================================================== */
  var RULES = [
    /* ---------------------------------------------- 绝对化用语（广告法） */
    {
      id: 'abs_01', category: 'absolute', severity: 'block',
      pattern: '最(好|强|便宜|低价|低|高|有效|安全|专业|大|新|先进|划算|值得|受欢迎|火爆)', display: '最好/最强/最便宜…',
      reason: '绝对化用语（"最"字类）不能用于广告宣传。',
      alternatives: ['比较适合', '在同类里表现不错', '个人更推荐']
    },
    {
      id: 'abs_02', category: 'absolute', severity: 'block',
      pattern: '第一(名|品牌|款|家|选择|梯队)', display: '第一名/第一品牌…',
      reason: '排名类绝对化表述需要权威依据，普通商家内容不建议使用。',
      alternatives: ['比较热门的选择', '很多人在用的款式']
    },
    {
      id: 'abs_03', category: 'absolute', severity: 'block', term: '唯一',
      reason: '"唯一"属于绝对化用语。',
      alternatives: ['比较少见的设计', '我目前用下来比较特别的']
    },
    {
      id: 'abs_04', category: 'absolute', severity: 'block', term: '顶级',
      reason: '"顶级"属于绝对化用语。',
      alternatives: ['高配版本', '品质不错']
    },
    {
      id: 'abs_05', category: 'absolute', severity: 'block', term: '极致',
      reason: '"极致"属于绝对化用语。',
      alternatives: ['很细腻', '体验不错']
    },
    {
      id: 'abs_06', category: 'absolute', severity: 'block', term: '绝对',
      reason: '"绝对"属于绝对化用语。',
      alternatives: ['基本可以', '大多数情况下']
    },
    {
      id: 'abs_07', category: 'absolute', severity: 'block', term: '100%',
      reason: '"100%"是绝对化承诺，无法保证。',
      alternatives: ['大多数情况下', '在我这次实测里']
    },
    {
      id: 'abs_08', category: 'absolute', severity: 'block', term: '全网最低',
      reason: '"全网最低"属于价格绝对化，且需要全网比价依据。',
      alternatives: ['本场活动价', '当前直播间的价格']
    },
    {
      id: 'abs_09', category: 'absolute', severity: 'block', term: '史上最低',
      reason: '"史上最低"属于价格绝对化。',
      alternatives: ['本场活动价', '这次的活动力度']
    },
    {
      id: 'abs_10', category: 'absolute', severity: 'block', term: '永久',
      reason: '"永久"属于无法验证的绝对化承诺。',
      alternatives: ['日常持妆', '维持一段时间']
    },
    {
      id: 'abs_11', category: 'absolute', severity: 'block', term: '万能',
      reason: '"万能"属于夸大宣传。',
      alternatives: ['适用场景比较多', '日常够用']
    },
    {
      id: 'abs_12', category: 'absolute', severity: 'block', term: '彻底',
      reason: '"彻底"属于绝对化表述。',
      alternatives: ['明显改善', '更干净一些']
    },
    {
      id: 'abs_13', category: 'absolute', severity: 'block', term: '完全',
      reason: '"完全"容易构成绝对化承诺，建议加条件。',
      alternatives: ['基本', '大多数情况下']
    },
    {
      id: 'abs_14', category: 'absolute', severity: 'block', term: '零风险',
      reason: '"零风险"属于绝对化承诺。',
      alternatives: ['风险相对低', '建议先试用']
    },
    {
      id: 'abs_15', category: 'absolute', severity: 'block', term: '无副作用',
      reason: '"无副作用"属于绝对化/医疗化承诺。',
      alternatives: ['建议先做局部试用', '大多数人使用没有不适（以实际体验为准）']
    },
    {
      id: 'abs_16', category: 'absolute', severity: 'block', pattern: '永不(脱妆|掉色|暗沉|卡粉)', display: '永不脱妆…',
      reason: '"永不…"属于绝对化承诺。',
      alternatives: ['持妆更久一些', '我实测到 8 小时基本没怎么暗沉']
    },
    {
      id: 'abs_17', category: 'absolute', severity: 'block', pattern: '绝不(脱妆|掉色|暗沉|卡粉)', display: '绝不脱妆…',
      reason: '"绝不…"属于绝对化承诺。',
      alternatives: ['比较不容易脱妆', '日常通勤够用']
    },
    {
      id: 'abs_18', category: 'absolute', severity: 'block', term: '保证',
      reason: '"保证"属于承诺性用语，效果/物流/库存都无法保证。',
      alternatives: ['建议先试用', '以实际使用为准', '我会在直播间说明']
    },

    /* -------------------------------------------------------- 夸大承诺 */
    {
      id: 'exa_01', category: 'exaggeration', severity: 'block', term: '保证效果',
      reason: '不能承诺具体效果。',
      alternatives: ['效果因人而异', '建议先试用']
    },
    {
      id: 'exa_02', category: 'exaggeration', severity: 'block', term: '立刻见效',
      reason: '"立刻见效"属于夸大的时效承诺。',
      alternatives: ['坚持使用一段时间后观察', '上妆后能马上看到妆效']
    },
    {
      id: 'exa_03', category: 'exaggeration', severity: 'block', term: '立竿见影',
      reason: '"立竿见影"属于夸大承诺。',
      alternatives: ['使用后能感受到变化', '坚持用一段时间看看']
    },
    {
      id: 'exa_04', category: 'exaggeration', severity: 'block', pattern: '(一|1|3|三|7|七|三)\\s*(秒|天|周|次)(变白|见效|祛痘|消除|根除)', display: 'X秒/天见效…',
      reason: '具体的"X 秒/天见效"属于无法验证的时效承诺。',
      alternatives: ['持续使用一段时间后观察', '妆效是即时可见的']
    },
    {
      id: 'exa_05', category: 'exaggeration', severity: 'block', term: '秒变',
      reason: '"秒变"属于夸张承诺。',
      alternatives: ['上妆后明显不同', '妆效变化肉眼可见']
    },
    {
      id: 'exa_06', category: 'exaggeration', severity: 'block', term: '包治',
      reason: '"包治"属于医疗/夸大承诺。',
      alternatives: ['针对…问题有帮助（需谨慎表述）']
    },
    {
      id: 'exa_07', category: 'exaggeration', severity: 'block', term: '药到病除',
      reason: '医疗化承诺，化妆品不得使用。',
      alternatives: ['帮助改善使用体验']
    },
    {
      id: 'exa_08', category: 'exaggeration', severity: 'block', term: '一夜回春',
      reason: '"一夜回春"属于夸大承诺。',
      alternatives: ['使用后状态看起来更好']
    },
    {
      id: 'exa_09', category: 'exaggeration', severity: 'block', term: '零毛孔',
      reason: '"零毛孔"属于无法验证的绝对化描述。',
      alternatives: ['视觉上更细腻', '毛孔看起来更不明显']
    },
    {
      id: 'exa_10', category: 'exaggeration', severity: 'block', term: '立刻拥有',
      reason: '"立刻拥有"属于夸大承诺。',
      alternatives: ['使用后能看到妆效']
    },
    {
      id: 'exa_11', category: 'exaggeration', severity: 'block', term: '永不脱妆',
      reason: '"永不脱妆"属于绝对化承诺。',
      alternatives: ['持妆更久', '我实测 8 小时基本完整']
    },
    {
      id: 'exa_12', category: 'exaggeration', severity: 'block', term: '七天见效',
      reason: '具体天数见效属于无法验证的承诺。',
      alternatives: ['坚持使用一段时间后观察']
    },
    {
      id: 'exa_13', category: 'exaggeration', severity: 'block', term: '永久美白',
      reason: '"永久美白"属于绝对化/功效承诺。',
      alternatives: ['提亮肤色（若产品有美白特证再按资质表述）']
    },
    {
      id: 'exa_14', category: 'exaggeration', severity: 'block', term: '越用越白',
      reason: '"越用越白"属于功效承诺，需要特证与依据。',
      alternatives: ['提亮效果因人而异', '肤色看起来更均匀']
    },
    {
      id: 'exa_15', category: 'exaggeration', severity: 'block', term: '彻底根除',
      reason: '"彻底根除"属于绝对化+医疗化承诺。',
      alternatives: ['帮助改善', '日常护理更稳定']
    },
    {
      id: 'exa_16', category: 'exaggeration', severity: 'block', term: '无任何副作用',
      reason: '绝对化安全承诺。',
      alternatives: ['大多数人使用没有不适（因人而异）', '建议先局部试用']
    },

    /* -------------------------------------------------------- 医疗功效 */
    { id: 'med_01', category: 'medical', severity: 'block', term: '消炎', reason: '化妆品不得宣称医疗作用。', alternatives: ['帮助舒缓使用感'] },
    { id: 'med_02', category: 'medical', severity: 'block', term: '杀菌', reason: '化妆品不得宣称杀菌/抗菌医疗作用。', alternatives: ['保持清洁'] },
    { id: 'med_03', category: 'medical', severity: 'block', term: '抑菌', reason: '抑菌属于医疗/卫生功效宣称，普通化妆品不宜使用。', alternatives: ['日常清洁'] },
    { id: 'med_04', category: 'medical', severity: 'block', term: '抗炎', reason: '医疗功效宣称，化妆品禁用。', alternatives: ['舒缓使用感'] },
    { id: 'med_05', category: 'medical', severity: 'block', term: '祛痘', reason: '祛痘属于医疗功效，普通化妆品不得宣称。', alternatives: ['帮助改善痘痘肌的妆效', '痘印处更服帖（不承诺治疗）'] },
    { id: 'med_06', category: 'medical', severity: 'block', term: '抗过敏', reason: '抗过敏属于医疗功效。', alternatives: ['敏感肌建议先试用', '根据自己肤质选择'] },
    { id: 'med_07', category: 'medical', severity: 'block', term: '抗敏', reason: '抗敏属于医疗功效表述。', alternatives: ['适合敏感肌参考（需自己试用确认）'] },
    { id: 'med_08', category: 'medical', severity: 'block', term: '医用', reason: '普通化妆品不得使用"医用"表述。', alternatives: ['院线风格（需资质）', '专业线产品（若有依据）'] },
    { id: 'med_09', category: 'medical', severity: 'block', term: '药妆', reason: '"药妆"属于违规宣称。', alternatives: ['功效型护肤品（需资质）'] },
    { id: 'med_10', category: 'medical', severity: 'block', term: '处方', reason: '处方属医疗场景，化妆品不得提及。', alternatives: [] },
    { id: 'med_11', category: 'medical', severity: 'block', term: '治疗', reason: '化妆品不得宣称治疗作用。', alternatives: ['帮助改善妆效/使用体验'] },
    { id: 'med_12', category: 'medical', severity: 'block', term: '疗效', reason: '化妆品不得宣称疗效。', alternatives: ['使用体验/妆效'] },
    { id: 'med_13', category: 'medical', severity: 'block', term: '排毒', reason: '"排毒"属于虚假功效宣称。', alternatives: ['清洁使用感'] },
    { id: 'med_14', category: 'medical', severity: 'block', term: '促进伤口愈合', reason: '医疗功效宣称，化妆品禁用。', alternatives: [] },
    { id: 'med_15', category: 'medical', severity: 'block', term: '医美级', reason: '"医美级"属于医疗化夸大表述。', alternatives: ['妆效接近专业上妆效果'] },

    /* ------------------------------------------------------ 违规导流 */
    { id: 'ban_01', category: 'ban', severity: 'block', term: '加微信', reason: '引导站外/私下交易，平台规则不允许。', alternatives: ['点进直播间咨询', '在平台内私信我（按平台功能）'] },
    { id: 'ban_02', category: 'ban', severity: 'block', term: '加V', reason: '引导私下交易。', alternatives: ['点进直播间'] },
    { id: 'ban_03', category: 'ban', severity: 'block', term: '私信我', reason: '站外导流风险，建议用平台内互动。', alternatives: ['在直播间问我', '评论区留言'] },
    { id: 'ban_04', category: 'ban', severity: 'block', term: '扫二维码', reason: '引导站外，平台内容不允许。', alternatives: ['点进直播间', '看主页橱窗（平台内）'] },
    { id: 'ban_05', category: 'ban', severity: 'block', term: '站外链接', reason: '站外导流违规。', alternatives: ['平台内商品卡/直播间'] },
    { id: 'ban_06', category: 'ban', severity: 'block', pattern: '(淘宝|天猫|拼多多|京东|小红书)\\s*(搜索|下单|购买|链接)', display: '去其他平台搜索/购买', reason: '引导到其他平台成交，违规。', alternatives: ['在本直播间下单'] },
    { id: 'ban_07', category: 'ban', severity: 'block', term: '好评返现', reason: '诱导好评违规。', alternatives: ['有任何问题可以联系客服（平台内）'] },
    { id: 'ban_08', category: 'ban', severity: 'block', term: '刷单', reason: '虚假交易违规。', alternatives: [] },
    { id: 'ban_09', category: 'ban', severity: 'block', term: '私下交易', reason: '私下交易无保障且违规。', alternatives: ['在直播间/小黄车下单'] },
    { id: 'ban_10', category: 'ban', severity: 'block', term: '低价代购', reason: '代购/非授权渠道风险。', alternatives: ['认准官方渠道'] },
    { id: 'ban_11', category: 'ban', severity: 'block', term: '加群', reason: '引导站外社群。', alternatives: ['关注直播间/粉丝群（平台内）'] },
    { id: 'ban_12', category: 'ban', severity: 'block', term: '公众号', reason: '站外导流风险。', alternatives: ['平台内账号主页'] },

    /* -------------------------------------------- 价格与活动（需确认） */
    {
      id: 'pri_01', category: 'price', severity: 'block', term: '原价',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '没有真实成交依据的"原价"属于价格误导；活动价需与直播间一致。',
      alternatives: ['日常价（需确认）', '本场活动价']
    },
    {
      id: 'pri_02', category: 'price', severity: 'block', term: '划线价',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '划线价需要真实价格依据。',
      alternatives: ['本场活动价']
    },
    {
      id: 'pri_03', category: 'price', severity: 'block', term: '亏本',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '"亏本"属于无法验证的价格说法。',
      alternatives: ['这场的活动力度', '比日常更划算']
    },
    {
      id: 'pri_04', category: 'price', severity: 'block', term: '清仓价',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '清仓价需真实依据。',
      alternatives: ['本场活动价']
    },
    {
      id: 'pri_05', category: 'price', severity: 'block', term: '跳楼价',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '夸张价格表述。',
      alternatives: ['本场活动价']
    },
    {
      id: 'pri_06', category: 'price', severity: 'block', term: '买一送一',
      requiresConfirm: 'activity', confirmedSeverity: 'pass', unconfirmedSeverity: 'block',
      reason: '赠品/件数必须与直播间实际活动一致，未确认不能写。',
      alternatives: ['拍下送赠品（以直播间为准）', '具体赠品以直播间为准']
    },
    {
      id: 'pri_07', category: 'price', severity: 'block', pattern: '拍一?发(\\d+)', display: '拍一发X',
      requiresConfirm: 'activity', confirmedSeverity: 'pass', unconfirmedSeverity: 'block',
      reason: '件数必须与直播间实际活动一致，未确认不能写。',
      alternatives: ['具体件数以直播间为准']
    },
    {
      id: 'pri_08', category: 'price', severity: 'block', term: '免费送',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '"免费送"可能与实际规则不符。',
      alternatives: ['送赠品（以直播间规则为准）']
    },
    {
      id: 'pri_09', category: 'price', severity: 'block', term: '0元',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '"0 元"需真实活动规则。',
      alternatives: ['活动价（以直播间为准）']
    },
    {
      id: 'pri_10', category: 'price', severity: 'block', term: '白送',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '夸大赠品承诺。',
      alternatives: ['送赠品（以直播间为准）']
    },
    {
      id: 'pri_11', category: 'price', severity: 'block', term: '限时秒杀',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '限时/秒杀需真实活动与时间。',
      alternatives: ['本场限时活动（以直播间为准）']
    },
    {
      id: 'pri_12', category: 'price', severity: 'block', term: '最后一天',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '时间类稀缺话术需真实依据，不能天天最后一天。',
      alternatives: ['本场活动（以直播间为准）']
    },
    {
      id: 'pri_13', category: 'price', severity: 'block', term: '仅此一次',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '稀缺性表述需真实依据。',
      alternatives: ['这场活动的机制']
    },
    {
      id: 'pri_14', category: 'price', severity: 'block', term: '假一赔十',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '赔付承诺需平台/店铺规则支持。',
      alternatives: ['支持平台售后保障']
    },
    {
      id: 'pri_16', category: 'price', severity: 'block',
      pattern: '\\d+(?:\\.\\d+)?\\s*(元|块|折)', display: '具体价格数字',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '活动未确认时不得写具体价格/折扣数字。',
      alternatives: ['以直播间价格为准']
    },
    {
      id: 'pri_17', category: 'price', severity: 'block',
      pattern: '拍一?发[一二三四五六七八九十0-9]+', display: '拍一发X',
      requiresConfirm: 'activity', confirmedSeverity: 'pass', unconfirmedSeverity: 'block',
      reason: '件数必须与直播间实际活动一致，未确认不能写。',
      alternatives: ['件数以直播间为准']
    },
    {
      id: 'pri_15', category: 'price', severity: 'block', term: '支持比价',
      requiresConfirm: 'activity', confirmedSeverity: 'caution', unconfirmedSeverity: 'block',
      reason: '比价承诺需真实可核验。',
      alternatives: ['可以对照日常价看看']
    },

    /* ------------------------------------------------- 慎用（需证明） */
    { id: 'cau_01', category: 'caution', severity: 'caution', term: '国家级', reason: '"国家级"属于绝对化/需资质证明。', alternatives: ['专业线（需依据）', '品质不错'] },
    { id: 'cau_02', category: 'caution', severity: 'caution', term: '世界级', reason: '需权威依据。', alternatives: ['品质不错'] },
    { id: 'cau_03', category: 'caution', severity: 'caution', term: '最高级', reason: '绝对化用语。', alternatives: ['比较高配', '品质不错'] },
    { id: 'cau_04', category: 'caution', severity: 'caution', term: '首个', reason: '需权威依据。', alternatives: ['比较早推出的'] },
    { id: 'cau_05', category: 'caution', severity: 'caution', term: '领先', reason: '需数据/第三方依据。', alternatives: ['表现不错'] },
    { id: 'cau_06', category: 'caution', severity: 'caution', term: '独家', reason: '需授权/独家协议依据。', alternatives: ['这次合作款（需确认）'] },
    { id: 'cau_07', category: 'caution', severity: 'caution', term: '特供', reason: '需资质/授权依据。', alternatives: ['专场款（需确认）'] },
    { id: 'cau_08', category: 'caution', severity: 'caution', term: '专供', reason: '需资质/授权依据。', alternatives: ['专场款（需确认）'] },
    { id: 'cau_09', category: 'caution', severity: 'caution', term: '纯天然', reason: '"纯天然"需检测/认证依据，易被认定虚假宣传。', alternatives: ['添加了植物成分（按成分表）'] },
    { id: 'cau_10', category: 'caution', severity: 'caution', term: '天然', reason: '需成分/认证依据，避免暗示绝对安全。', alternatives: ['含植物来源成分（按成分表）'] },
    { id: 'cau_11', category: 'caution', severity: 'caution', term: '院线级', reason: '需资质/授权依据。', alternatives: ['妆效偏专业感'] },
    { id: 'cau_12', category: 'caution', severity: 'caution', term: '大牌平替', reason: '可能构成贬低或虚假对比。', alternatives: ['同类型里性价比不错'] },
    { id: 'cau_13', category: 'caution', severity: 'caution', term: '敏感肌可用', reason: '需斑贴测试/检测报告依据。', alternatives: ['敏感肌建议先局部试用'] },
    { id: 'cau_14', category: 'caution', severity: 'caution', term: '孕妇可用', reason: '需安全性依据，且属特殊人群宣称。', alternatives: ['孕期使用前建议咨询医生'] },
    { id: 'cau_15', category: 'caution', severity: 'caution', term: '婴儿可用', reason: '儿童化妆品有专门法规，不得随意宣称。', alternatives: [] },
    { id: 'cau_16', category: 'caution', severity: 'caution', term: '食品级', reason: '非食品不得宣称食品级。', alternatives: ['成分温和（需依据）'] },
    { id: 'cau_17', category: 'caution', severity: 'caution', term: '可食用', reason: '化妆品不得宣称可食用。', alternatives: [] },
    { id: 'cau_18', category: 'caution', severity: 'caution', term: '零刺激', reason: '绝对化安全表述，需依据。', alternatives: ['温和配方（需依据）', '建议先试用'] },
    { id: 'cau_19', category: 'caution', severity: 'caution', term: '无添加', reason: '"无添加"需明确范围与依据。', alternatives: ['不额外添加（需成分表支持）'] },
    { id: 'cau_20', category: 'caution', severity: 'caution', term: '药监局认证', reason: '备案≠认证，表述需准确。', alternatives: ['已完成化妆品备案（以实际备案为准）'] },
    { id: 'cau_21', category: 'caution', severity: 'caution', term: '专利', reason: '需专利号/证书依据。', alternatives: ['有相关技术（需确认专利号）'] },
    { id: 'cau_22', category: 'caution', severity: 'caution', term: '美白', reason: '"美白"需特殊化妆品注册/特证；无资质时建议用"提亮"。', alternatives: ['提亮肤色', '改善暗沉妆效'] },

    /* -------------------------------------- 内部词（仅客户模式扫描） */
    { id: 'int_01', category: 'internal', severity: 'block', term: '案例库', reason: '客户版不展示案例库。', alternatives: ['参考样例', '拍法参考'] },
    { id: 'int_02', category: 'internal', severity: 'block', term: '模型与口径', reason: '客户版不展示模型口径。', alternatives: ['评估说明'] },
    { id: 'int_03', category: 'internal', severity: 'block', term: '技能与评测', reason: '客户版不展示技能评测。', alternatives: ['能力说明'] },
    { id: 'int_04', category: 'internal', severity: 'block', pattern: '\\bskill\\b', display: 'skill', reason: '客户版不出现 skill 字样。', alternatives: ['能力'] },
    { id: 'int_05', category: 'internal', severity: 'block', term: '熵权', reason: '内部赋权方法，客户版不展示。', alternatives: ['综合评估'] },
    { id: 'int_06', category: 'internal', severity: 'block', term: 'CRITIC', reason: '内部赋权方法，客户版不展示。', alternatives: ['综合评估'] },
    { id: 'int_07', category: 'internal', severity: 'block', term: '经验贝叶斯', reason: '内部统计方法，客户版不展示。', alternatives: ['综合评估'] },
    { id: 'int_08', category: 'internal', severity: 'block', pattern: '\\bPLS\\b', display: 'PLS', reason: '内部统计方法，客户版不展示。', alternatives: ['综合评估'] },
    { id: 'int_09', category: 'internal', severity: 'block', pattern: 'formative( index)?', display: 'formative index', reason: '内部方法论术语，客户版不展示。', alternatives: ['综合打分'] },
    { id: 'int_10', category: 'internal', severity: 'block', term: '金标', reason: '内部评估术语，客户版不展示。', alternatives: ['人工核对样本'] },
    { id: 'int_11', category: 'internal', severity: 'block', term: '指标池', reason: '内部术语，客户版不展示。', alternatives: ['评估维度'] },
    { id: 'int_12', category: 'internal', severity: 'block', term: '权重矩阵', reason: '内部术语，客户版不展示。', alternatives: ['评估比重'] },
    { id: 'int_13', category: 'internal', severity: 'block', pattern: 'v?2\\.0\\.0[\\w-]*', display: 'v2.0.0-frozen', reason: '内部版本号，客户版不展示。', alternatives: ['当前版本'] },
    { id: 'int_14', category: 'internal', severity: 'block', term: '冻结版', reason: '内部版本术语，客户版不展示。', alternatives: ['当前版本'] },
    { id: 'int_15', category: 'internal', severity: 'block', term: 'DEI_class', reason: '内部字段名，客户版不展示。', alternatives: ['综合分'] },
    { id: 'int_16', category: 'internal', severity: 'block', term: 'class_weights', reason: '内部字段名，客户版不展示。', alternatives: ['评估设置'] },
    { id: 'int_17', category: 'internal', severity: 'block', term: 'prior_only', reason: '内部字段名，客户版不展示。', alternatives: ['参考值'] },
    { id: 'int_18', category: 'internal', severity: 'block', term: '校准状态', reason: '内部术语，客户版不展示。', alternatives: ['数据状态'] },
    { id: 'int_19', category: 'internal', severity: 'block', term: '敏感性分析', reason: '内部术语，客户版不展示。', alternatives: ['稳定性说明'] },
    { id: 'int_20', category: 'internal', severity: 'block', term: '贝叶斯收缩', reason: '内部统计方法，客户版不展示。', alternatives: ['综合评估'] }
  ];

  /* --------------------------------------------------------------- 工具 */
  function normalize(text) { return String(text == null ? '' : text); }
  function escapeReg(s) { return String(s || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  function compileRule(rule) {
    if (rule._re !== undefined) { return rule._re; }
    if (rule.pattern) {
      try { rule._re = new RegExp(rule.pattern, 'gi'); }
      catch (e) { rule._re = null; }
    } else {
      rule._re = null;
    }
    return rule._re;
  }
  function findMatches(src, rule) {
    var out = [];
    if (rule.pattern) {
      var re = compileRule(rule);
      if (!re) { return out; }
      re.lastIndex = 0;
      var m;
      while ((m = re.exec(src)) !== null) {
        if (!m[0]) { re.lastIndex++; continue; }
        out.push({ index: m.index, length: m[0].length, matched: m[0] });
        if (out.length > 500) { break; }
      }
    } else if (rule.term) {
      var term = rule.term;
      var from = 0;
      var lowerSrc = src.toLowerCase();
      var lowerTerm = term.toLowerCase();
      while (from <= src.length - term.length) {
        var idx = lowerSrc.indexOf(lowerTerm, from);
        if (idx < 0) { break; }
        out.push({ index: idx, length: term.length, matched: src.substr(idx, term.length) });
        from = idx + term.length;
        if (out.length > 500) { break; }
      }
    }
    return out;
  }

  function severityFor(rule, opts) {
    if (rule.requiresConfirm === 'activity') {
      if (!opts.activityConfirmed) {
        return rule.unconfirmedSeverity || 'block';
      }
      return rule.confirmedSeverity || 'pass';
    }
    return rule.severity || CATEGORIES[rule.category] && CATEGORIES[rule.category].severity || 'caution';
  }

  /**
   * 检查一段文案
   * @param {string} text
   * @param {Object} opts
   *   mode: 'provider'(默认) | 'customer'（customer 额外扫内部词）
   *   activityConfirmed: boolean（默认 false；false 时价格/赠品/时间类一律 block）
   *   strict: boolean（true 时 caution 也算 not ok）
   *   maxHits: number（默认 50）
   * @returns {{ok, level, hits, sanitized, summary, notes, mode, activityConfirmed}}
   */
  function checkText(text, opts) {
    var o = opts || {};
    var src = normalize(text);
    var mode = o.mode === 'customer' ? 'customer' : 'provider';
    var activityConfirmed = o.activityConfirmed === true;
    var maxHits = o.maxHits == null ? 50 : o.maxHits;
    var rawHits = [];
    var seenSpan = {};

    RULES.forEach(function (rule) {
      if (rule.category === 'internal' && mode !== 'customer') { return; }
      var sev = severityFor(rule, { activityConfirmed: activityConfirmed });
      if (sev === 'pass') { return; }
      var matches = findMatches(src, rule);
      if (!matches.length) { return; }
      matches.forEach(function (m) {
        var key = m.index + ':' + m.length;
        var prev = seenSpan[key];
        if (prev && SEVERITY_RANK[prev.severity] >= SEVERITY_RANK[sev]) { return; }
        var hit = {
          id: rule.id,
          category: rule.category,
          categoryLabel: CATEGORIES[rule.category] ? CATEGORIES[rule.category].label : rule.category,
          severity: sev,
          term: rule.display || rule.term || (rule.pattern || ''),
          matched: m.matched,
          index: m.index,
          length: m.length,
          reason: rule.reason || (CATEGORIES[rule.category] ? CATEGORIES[rule.category].tip : ''),
          alternatives: (rule.alternatives || []).slice(0, 3),
          requiresConfirm: rule.requiresConfirm || null,
          confirmed: rule.requiresConfirm ? activityConfirmed : null,
          note: rule.note || ''
        };
        if (prev) {
          // 替换为更严重的命中
          for (var i = 0; i < rawHits.length; i++) {
            if (rawHits[i].index === m.index && rawHits[i].length === m.length) {
              rawHits[i] = hit;
              seenSpan[key] = hit;
              return;
            }
          }
        }
        seenSpan[key] = hit;
        rawHits.push(hit);
      });
    });

    rawHits.sort(function (a, b) { return a.index - b.index; });
    if (rawHits.length > maxHits) { rawHits = rawHits.slice(0, maxHits); }

    var blockCount = 0;
    var cautionCount = 0;
    rawHits.forEach(function (h) {
      if (h.severity === 'block') { blockCount++; } else if (h.severity === 'caution') { cautionCount++; }
    });
    var level = blockCount ? 'block' : (cautionCount ? 'caution' : 'pass');
    var notes = [];
    if (!activityConfirmed) {
      notes.push('活动信息未确认：价格/赠品/时间/件数类表述按"不可写"处理，请先在量表中确认活动详情。');
    }
    if (mode === 'customer') {
      notes.push('客户版检查：命中内部词会阻止展示，请改用业务说法（或把细节放进仅服务商可见的说明）。');
    }

    return {
      ok: level === 'pass' || (level === 'caution' && !o.strict),
      level: level,
      hits: rawHits,
      sanitized: sanitizeText(src, rawHits),
      summary: buildSummary(rawHits, blockCount, cautionCount, mode, activityConfirmed),
      notes: notes,
      mode: mode,
      activityConfirmed: activityConfirmed
    };
  }

  function buildSummary(hits, blockCount, cautionCount, mode, activityConfirmed) {
    if (!hits.length) {
      return (mode === 'customer' ? '客户版文案检查通过。' : '没有发现需要修改的表述。')
        + (activityConfirmed ? '' : '（活动信息未确认时，脚本里不要写具体价格/赠品/时间。）');
    }
    var parts = [];
    parts.push('发现 ' + hits.length + ' 处需要留意');
    if (blockCount) { parts.push('其中 ' + blockCount + ' 处必须修改'); }
    if (cautionCount) { parts.push(cautionCount + ' 处建议修改'); }
    return parts.join('，') + '。';
  }

  /** 用替代说法替换命中项（从后往前替换，避免位置错乱） */
  function sanitizeText(text, hits) {
    var src = normalize(text);
    var list = hits;
    if (!list) {
      var res = checkText(src, { activityConfirmed: false, mode: 'provider' });
      list = res.hits;
    }
    list = list.slice().sort(function (a, b) { return b.index - a.index; });
    list.forEach(function (h) {
      if (!h.alternatives || !h.alternatives.length) { return; }
      var replace = h.alternatives[0];
      src = src.slice(0, h.index) + replace + src.slice(h.index + h.length);
    });
    return src;
  }

  /** 替换指定命中项为第 n 个替代说法（供前端"换一种说法"按钮） */
  function applyAlternative(text, hit, altIndex) {
    var src = normalize(text);
    var alt = hit && hit.alternatives && hit.alternatives[altIndex || 0];
    if (!alt || hit.index == null) { return src; }
    return src.slice(0, hit.index) + alt + src.slice(hit.index + hit.length);
  }

  /* ------------------------------------------------------ 脚本级检查 */
  var TEXT_KEYS = ['title', 'text', 'line', 'oral', 'dialogue', 'subtitle', 'cta', 'desc', 'note', 'hint', 'copy', 'saying', 'script'];
  var SKIP_KEYS = ['id', 'stage', 'type', 'role', 'category', 'path', 'tag', 'tags', 'scene', 'status', 'source', 'camera', 'shot', 'prop', 'props', 'light'];

  function collectTexts(script, basePath) {
    var out = [];
    function walk(node, path) {
      if (node == null) { return; }
      if (typeof node === 'string') {
        out.push({ path: path, text: node });
        return;
      }
      if (Object.prototype.toString.call(node) === '[object Array]') {
        node.forEach(function (item, i) { walk(item, path + '[' + i + ']'); });
        return;
      }
      if (typeof node === 'object') {
        Object.keys(node).forEach(function (k) {
          if (SKIP_KEYS.indexOf(k) >= 0) { return; }
          if (TEXT_KEYS.indexOf(k) >= 0) {
            walk(node[k], path ? path + '.' + k : k);
          } else if (typeof node[k] === 'object') {
            walk(node[k], path ? path + '.' + k : k);
          }
        });
      }
    }
    walk(script, basePath || 'script');
    return out;
  }

  function detectNumericActivity(text) {
    var out = [];
    var patterns = [
      { re: /(\d+(?:\.\d+)?)\s*(元|块|折|ml|毫升|g|克|小时|h|天)/gi, type: '价格/规格/时长数字' },
      { re: /(拍一?发|买一?送|送正装|送小样|赠品|免单|立减|优惠券|券后|到手价|直播间价)/g, type: '活动/赠品表述' },
      { re: /(仅限|只到|倒计时|最后|限量|库存)/g, type: '限时限量表述' }
    ];
    patterns.forEach(function (p) {
      p.re.lastIndex = 0;
      var m;
      while ((m = p.re.exec(text)) !== null) {
        out.push({ type: p.type, matched: m[0] });
        if (out.length > 20) { break; }
      }
    });
    return out;
  }

  /**
   * 检查脚本对象（兼容架构 §4 的 script 结构，也兼容任意嵌套文案）
   * @returns {{ok, level, hits, fieldHits, activity, summary, mode}}
   */
  function checkScript(script, opts) {
    var o = opts || {};
    var meta = (script && script.meta) || {};
    var confirmed = o.activityConfirmed != null ? o.activityConfirmed === true
      : (script && (script.activityConfirmed === true || (script.compliance && script.compliance.activityConfirmed === true)
        || (meta && meta.activityConfirmed === true)));
    var mode = o.mode === 'customer' ? 'customer' : 'provider';
    var texts = collectTexts(script);
    var fieldHits = [];
    var allHits = [];
    var maxBlock = 'pass';
    texts.forEach(function (t) {
      var r = checkText(t.text, { mode: mode, activityConfirmed: confirmed });
      if (r.hits.length) {
        fieldHits.push({ path: t.path, text: t.text, level: r.level, hits: r.hits });
        allHits = allHits.concat(r.hits);
        if (SEVERITY_RANK[r.level] > SEVERITY_RANK[maxBlock]) { maxBlock = r.level; }
      }
    });
    // 活动未确认的数字扫描
    var suspicious = [];
    if (!confirmed) {
      texts.forEach(function (t) {
        var found = detectNumericActivity(t.text);
        if (found.length) {
          suspicious.push({ path: t.path, text: t.text, matched: found });
        }
      });
    }
    var activity = {
      confirmed: confirmed,
      suspicious: suspicious,
      note: confirmed ? '活动信息已确认：价格/赠品/时间需与直播间实际一致。'
        : '活动信息未确认：脚本不应包含具体价格/赠品/时间；请用"以直播间为准"类占位。'
    };
    if (!confirmed && suspicious.length) { maxBlock = 'block'; }
    var ok = maxBlock === 'pass' || (maxBlock === 'caution' && !o.strict);
    return {
      ok: ok,
      level: maxBlock,
      hits: allHits.slice(0, 100),
      fieldHits: fieldHits.slice(0, 60),
      activity: activity,
      summary: (allHits.length ? '脚本中发现 ' + fieldHits.length + ' 处文案需要修改；' : '脚本文案检查通过；')
        + summaryActivity(confirmed, suspicious.length),
      mode: mode
    };
  }
  function summaryActivity(confirmed, count) {
    if (confirmed) { return '活动信息已确认。'; }
    return count ? '活动信息未确认，存在 ' + count + ' 处数字/活动表述，需改成占位。' : '活动信息未确认（未写具体数字）。';
  }

  /* ------------------------------------------------------------ 自查 */
  function validate() {
    var errors = [], warnings = [];
    var seen = {};
    RULES.forEach(function (r) {
      if (!r.id || seen[r.id]) { errors.push('规则 id 重复或缺失：' + (r.id || '?')); }
      seen[r.id] = 1;
      if (!CATEGORIES[r.category]) { errors.push(r.id + ' 类别非法：' + r.category); }
      if (!r.term && !r.pattern) { errors.push(r.id + ' 缺少 term/pattern'); }
      if (r.pattern) {
        try { new RegExp(r.pattern); } catch (e) { errors.push(r.id + ' 正则非法：' + r.pattern); }
      }
      if ((r.severity === 'block' || r.severity === 'caution') === false) { errors.push(r.id + ' severity 非法'); }
      if (!r.reason) { errors.push(r.id + ' 缺少 reason'); }
      if (r.severity === 'block' && (!r.alternatives || !r.alternatives.length) && r.category !== 'internal') {
        warnings.push(r.id + ' 为 block 但没有替代说法');
      }
    });
    // 冒烟
    try {
      var a = checkText('这款 100% 有效，加微信领试用装', {});
      if (a.level !== 'block' || a.hits.length < 2) { errors.push('冒烟失败：绝对化/导流未拦截'); }
      var b = checkText('点进直播间，报视频多送小样', {});
      if (b.level !== 'pass') { errors.push('冒烟失败：正常引导被误判：' + JSON.stringify(b.hits)); }
      var c = checkText('案例库里有 skill 和熵权说明', { mode: 'customer' });
      if (c.level !== 'block') { errors.push('冒烟失败：客户模式内部词未拦截'); }
      var d = checkText('案例库里有 skill 和熵权说明', { mode: 'provider' });
      if (d.level !== 'pass') { errors.push('冒烟失败：provider 模式不应拦截内部词'); }
      var e = checkText('拍一发六，今天 89 元', { activityConfirmed: false });
      if (e.level !== 'block') { errors.push('冒烟失败：活动未确认未拦截数字'); }
      var f = checkText('拍一发六，今天 89 元', { activityConfirmed: true });
      if (f.level === 'block') { errors.push('冒烟失败：活动已确认仍被 block'); }
      var g = checkScript({ meta: { title: '好用的粉底' }, timeline: [{ oral: '保证不脱妆 100%' }] }, { activityConfirmed: true });
      if (g.level !== 'block' || !g.fieldHits.length) { errors.push('冒烟失败：checkScript 未命中'); }
    } catch (e2) {
      errors.push('冒烟抛错：' + e2.message);
    }
    return { ok: errors.length === 0, errors: errors, warnings: warnings, stats: stats(), version: VERSION };
  }

  function stats() {
    var byCategory = {}, bySeverity = {};
    RULES.forEach(function (r) {
      byCategory[r.category] = (byCategory[r.category] || 0) + 1;
      var sev = r.severity || (CATEGORIES[r.category] && CATEGORIES[r.category].severity);
      bySeverity[sev] = (bySeverity[sev] || 0) + 1;
    });
    return {
      total: RULES.length,
      byCategory: byCategory,
      bySeverity: bySeverity,
      needsConfirmRules: RULES.filter(function (r) { return r.requiresConfirm === 'activity'; }).length,
      internalRules: RULES.filter(function (r) { return r.category === 'internal'; }).length
    };
  }

  function list(filter) {
    var f = filter || {};
    return RULES.filter(function (r) {
      if (f.category && r.category !== f.category) { return false; }
      if (f.severity && r.severity !== f.severity) { return false; }
      return true;
    }).map(function (r) {
      return {
        id: r.id, category: r.category, severity: r.severity,
        term: r.term || r.display || r.pattern,
        reason: r.reason, alternatives: (r.alternatives || []).slice(),
        requiresConfirm: r.requiresConfirm || null
      };
    });
  }

  function getAlternatives(term) {
    var hit = null;
    RULES.forEach(function (r) {
      if (hit) { return; }
      if (r.term === term || r.display === term) { hit = r; return; }
      if (r.pattern) {
        try { if (new RegExp('^(?:' + r.pattern + ')$', 'i').test(term)) { hit = r; } } catch (e) { /* ignore */ }
      }
    });
    return hit ? { id: hit.id, term: hit.display || hit.term, alternatives: (hit.alternatives || []).slice(), reason: hit.reason } : null;
  }

  /** 活动信息确认规则（给量表/脚本生成用） */
  var ACTIVITY_RULES = {
    requiredFields: ['activity_confirmed'],
    confirmChecklist: [
      '价格：到手价/原价/折扣是否与直播间一致',
      '赠品：件数、价值、是否限量',
      '时间：活动起止时间/场次',
      '限制：库存/地区/新客限制'
    ],
    unconfirmedPolicy: '活动未确认时，脚本/台词中不得出现具体价格、赠品件数、时间与"限时/最后一天"类表述；统一用"以直播间为准"占位。',
    confirmedPolicy: '活动已确认时，数字必须可核对、与直播间一致；不得虚构原价/划线价。'
  };

  return {
    version: VERSION,
    updatedAt: UPDATED_AT,
    categories: CATEGORIES,
    rules: RULES,
    activityRules: ACTIVITY_RULES,
    checkText: checkText,
    checkScript: checkScript,
    sanitizeText: sanitizeText,
    applyAlternative: applyAlternative,
    getAlternatives: getAlternatives,
    collectTexts: collectTexts,
    detectNumericActivity: detectNumericActivity,
    list: list,
    stats: stats,
    validate: validate
  };
});
