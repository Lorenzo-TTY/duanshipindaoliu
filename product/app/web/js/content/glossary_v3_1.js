/* =============================================================================
   LIVEFLOW Quant Studio · content/glossary_v3_1.js
   Round7 客户内容层：术语 hover 卡 / 指标通俗解释 / 图表读法 / 建议卡规范
   -----------------------------------------------------------------------------
   用途（客户可见，禁止内部词）：
   - 诊断页术语 hover 吸附卡（定义 + 怎么看 + 本片值怎么解释）；
   - 图表 tooltip / 指标表：I1–I9 / 4 维 / 因子分的一句话 + 高低含义 + 例子；
   - 图表标题与读法：雷达/维度条/时间轴热力/关键帧带/趋势；
   - 建议卡文案规范与检查：自然语言 + 时间 + 台词引用 + 改前→改后，
     禁止套路句/内部文档引用。
   导出：window.GLOSSARY_V31（别名 window.GLOSSARY_V3_1），node require 兼容。
   数据契约（每条 card）：{id, term, short(≤24字), how, for_value, avoid_internal, ...}
   ========================================================================== */
(function (root, factory) {
  'use strict';
  var api = factory();
  root.GLOSSARY_V31 = api;
  root.GLOSSARY_V3_1 = api;
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  var VERSION = '1.0.0';
  var UPDATED_AT = '2026-11-07';

  /* 客户版禁止出现的内部词（出现在任何客户文案里都算问题；只允许作为 avoid_internal 字段或内部规则存在） */
  var INTERNAL_TERMS = [
    '权重', '熵权', 'CRITIC', 'AHP', '经验贝叶斯', '贝叶斯', 'PLS', 'NIPALS', 'formative',
    'skill', 'SKILL', 'Skill', 'decompose', 'brief', 'model_spec', 'optimization_playbook',
    'references/', 'transcript.segments', 'transcript', 'segments', '[mm:ss]',
    'v1 规则模型', '多因子模型', '模型版本', '案例库', '金标', '指标池', '三层权重',
    'class_weights', 'prior_only', 'DEI_class', '冻结版', 'ASR', 'keyframes', 'shot_size',
    'K1', 'K2', 'K3', 'K4', 'K5', 'K6',
    '利益机制型', '效果证明型', '教程演示型', '剧情情绪型', '真人种草型', '无口播纯画面型',
    'A/B1/B2/C', '导流意图分类'
  ];

  /* 内部词 → 客户话术（safeText 用；按长度倒序替换） */
  var CUSTOMER_WORDING = {
    '权重': '重要性', '熵权': '综合打分', 'AHP': '评估方式', '经验贝叶斯': '综合校准',
    'PLS': '综合评估', 'skill': '能力', 'decompose': '素材拆解', 'brief': '推广信息',
    '案例库': '参考样例', '金标': '人工核对样例', 'ASR': '口播识别',
    'transcript': '口播文案', 'segments': '分段', 'keyframes': '关键帧', 'shot_size': '景别',
    'model_spec': '评估说明', 'v1 规则模型': '内置内容评估模型', '多因子模型': '内置内容评估模型',
    'K1': '类型一', 'K2': '类型二', 'K3': '类型三', 'K4': '类型四', 'K5': '类型五', 'K6': '类型六'
  };

  /* ======================================================================
     术语 hover 卡（≥30 条）
     short ≤24 字；how=怎么看；for_value=本片值怎么解释（可含 {value}/{band}）；
     score_kind: percentile|dei|confidence（有分数的卡用它生成本片值解释）
     ====================================================================== */
  var CARDS = [
    /* ---------------- 核心概念 ---------------- */
    {
      id: 'content_power', term: '内容导流力', aliases: ['导流力', '内容分'],
      short: '这条视频把观众带进直播间的综合能力', how: '看总分和四个方向：越高说明内容越能带来直播间流量。',
      for_value: '本片 {value} 分：{band}。', score_kind: 'percentile',
      related: ['dei', 'hook_power', 'proof_power', 'mechanism_power', 'cta_power'], used_in: ['diagnosis', 'radar', 'advice']
    },
    {
      id: 'hook_power', term: '钩子力', aliases: ['钩子'],
      short: '开头 3 秒能不能让人停下来', how: '看前 3 秒有没有点名人群、说清问题或利益。',
      for_value: '本片 {value} 分：越高说明开头越能抓住目标观众。', score_kind: 'percentile',
      related: ['content_power', 'timeline_segment'], used_in: ['radar', 'indicator_table', 'timeline']
    },
    {
      id: 'proof_power', term: '证明力', aliases: ['证据力'],
      short: '有没有让人看到效果的真实证据', how: '看有没有上脸、对比、测试或具体参数。',
      for_value: '本片 {value} 分：越高说明观众越容易相信效果。', score_kind: 'percentile',
      related: ['content_power', 'segment_advice'], used_in: ['radar', 'indicator_table', 'advice']
    },
    {
      id: 'mechanism_power', term: '机制力', aliases: ['转化机制'],
      short: '有没有给出“现在买”的理由', how: '看赠品、价格、限时或保障有没有讲清楚。',
      for_value: '本片 {value} 分：越高说明购买理由越充分。', score_kind: 'percentile',
      related: ['content_power', 'cta_power'], used_in: ['radar', 'advice']
    },
    {
      id: 'cta_power', term: '进房引导（CTA）', aliases: ['CTA', '引导力', '进房引导'],
      short: '结尾有没有让观众进直播间的明确动作', how: '看有没有“点进直播间”的指令 + 时间 + 专属福利。',
      for_value: '本片 {value} 分：越高说明观众越知道下一步去哪。', score_kind: 'percentile',
      related: ['content_power', 'timeline_segment'], used_in: ['radar', 'timeline', 'advice']
    },
    {
      id: 'dei', term: 'DEI（导流效果指数）', aliases: ['DEI', '导流效果指数', '导流效果分'],
      short: '把多个效果方向合成的一个 0–100 综合分', how: '看总分和档位；分数越高，整体导流效果越好。',
      for_value: '本片 {value} 分：{band}。', score_kind: 'dei',
      related: ['tier', 'dimension_score', 'confidence'], used_in: ['diagnosis', 'score_card', 'overview']
    },
    {
      id: 'score_total', term: '综合得分', aliases: ['总分', '综合分'],
      short: '所有评估项汇总后的 0–100 分', how: '先看档位，再看四个方向里最低的一项。',
      for_value: '本片 {value} 分：{band}。', score_kind: 'percentile',
      related: ['dei', 'tier'], used_in: ['diagnosis', 'overview']
    },
    {
      id: 'tier', term: '分数档位', aliases: ['档位', '分档'],
      short: '把分数分成标杆/值得/及格/待改/重做五档', how: '看档位标签，并和同类视频比位置；档位是相对的。',
      for_value: '本片档位：{value}。', score_kind: 'dei',
      related: ['dei', 'score_total'], used_in: ['diagnosis', 'overview', 'badge']
    },
    {
      id: 'dimension_score', term: '维度分', aliases: ['维度得分', '方向分'],
      short: '几个评估方向各自的 0–100 分', how: '看每个方向的高低，先补最低的那个方向。',
      for_value: '本片该方向 {value} 分：{band}。', score_kind: 'percentile',
      related: ['indicator_score', 'radar'], used_in: ['radar', 'dimension_bar']
    },
    {
      id: 'indicator_score', term: '指标分', aliases: ['指标得分', '观察点分'],
      short: '每个观察点各自的 0–100 分', how: '用来定位问题出在哪：先看低分观察点，再看它属于哪个方向。',
      for_value: '本片该观察点 {value} 分：{band}。', score_kind: 'percentile',
      related: ['dimension_score', 'indicator_table'], used_in: ['indicator_table', 'chart_tooltip']
    },

    /* ---------------- 时间轴/素材 ---------------- */
    {
      id: 'timeline_segment', term: '时间轴分段', aliases: ['分段', '时间轴'],
      short: '按时间把视频分成开场/产品/证明/引导等段', how: '一段一段看：每段说了什么、画面给了什么、建议改什么。',
      for_value: '本片共 {count} 段，逐段建议见下方。',
      related: ['keyframe', 'stage_hook', 'stage_product'], used_in: ['timeline', 'advice']
    },
    {
      id: 'keyframe', term: '关键帧', aliases: ['关键画面', '截图'],
      short: '视频里关键时刻的截图', how: '点任意关键帧，画面会跳到对应时间，方便对照台词。',
      for_value: '本片已提取 {count} 张关键帧。',
      related: ['timeline_segment', 'keyframe_strip'], used_in: ['keyframe_strip', 'timeline']
    },
    {
      id: 'asr', term: '口播识别', aliases: ['语音识别', 'ASR'],
      short: '自动把视频里的说话转成文字', how: '识别完成后，每段台词会和画面对齐；识别失败时会明确提示。',
      for_value: '本片口播文字来源：{value}。',
      related: ['transcript', 'confidence', 'index_status'], used_in: ['index', 'diagnosis']
    },
    {
      id: 'transcript', term: '口播文案', aliases: ['台词', '文案'],
      short: '视频里实际说出口的话', how: '逐段对照台词与画面，确认说到的卖点有没有画面证据。',
      for_value: '本片识别到 {count} 字口播。',
      related: ['asr', 'transcript_quote'], used_in: ['timeline', 'advice']
    },
    {
      id: 'stage_hook', term: '开场段', aliases: ['S1', '钩子段'],
      short: '视频开头抓人的那几秒', how: '看有没有点名人群、给具体问题或结果。',
      for_value: '本片开场段建议看“钩子力”和对应逐段建议。',
      related: ['hook_power', 'timeline_segment'], used_in: ['timeline']
    },
    {
      id: 'stage_product', term: '产品段', aliases: ['S2', '产品介绍段'],
      short: '介绍产品与核心利益的段落', how: '看卖点是否聚焦、是否有画面和台词对应。',
      for_value: '本片产品段建议看“证明力”和逐段建议。',
      related: ['proof_power', 'timeline_segment'], used_in: ['timeline']
    },
    {
      id: 'stage_proof', term: '证明段', aliases: ['证明段'],
      short: '给出效果证据的段落', how: '看有没有上脸、对比、测试或参数。',
      for_value: '本片证明段建议看“证明力”和逐段建议。',
      related: ['proof_power', 'timeline_segment'], used_in: ['timeline']
    },
    {
      id: 'stage_mechanism', term: '机制段', aliases: ['S3', '权益段', '机制'],
      short: '讲活动与购买理由的段落', how: '看权益讲清楚没有、是否和直播间一致。',
      for_value: '本片机制段建议看“机制力”和逐段建议。',
      related: ['mechanism_power', 'timeline_segment'], used_in: ['timeline']
    },
    {
      id: 'stage_cta', term: '引导段', aliases: ['S4', '进房段'],
      short: '让观众进直播间的收尾段落', how: '看有没有明确动作 + 时间 + 专属福利。',
      for_value: '本片引导段建议看“进房引导”和逐段建议。',
      related: ['cta_power', 'timeline_segment'], used_in: ['timeline']
    },

    /* ---------------- 图表 ---------------- */
    {
      id: 'radar', term: '雷达图', aliases: ['能力雷达'],
      short: '几个方向的强弱一眼看全', how: '越靠外越强；先看凹进去的那个方向。',
      for_value: '本片雷达图显示各方向相对强弱。', related: ['dimension_score', 'dimension_bar'], used_in: ['chart']
    },
    {
      id: 'dimension_bar', term: '维度条', aliases: ['方向条'],
      short: '每个方向的得分长条', how: '从高到低看，优先补最低那条。',
      for_value: '本片各方向得分见下方长条。', related: ['dimension_score', 'radar'], used_in: ['chart']
    },
    {
      id: 'timeline_heat', term: '时间轴热力', aliases: ['时间热力'],
      short: '按时间看哪段内容更有效', how: '颜色越暖表示这段表现越好；点击色块跳到对应时间。',
      for_value: '本片每段的相对表现见热力条。', related: ['timeline_segment', 'segment_advice'], used_in: ['chart']
    },
    {
      id: 'keyframe_strip', term: '关键帧带', aliases: ['画面条'],
      short: '关键画面按时间排成一条', how: '点击任意画面，视频会跳到那一刻。',
      for_value: '本片关键帧见画面条。', related: ['keyframe', 'timeline_segment'], used_in: ['chart']
    },
    {
      id: 'trend', term: '历史对比', aliases: ['趋势', '版本对比'],
      short: '和上一次诊断比变好还是变差', how: '看分数变化和问题是否被改掉；连续下降要优先找原因。',
      for_value: '本片历史对比显示分数与问题变化。', related: ['history_version', 'confidence'], used_in: ['chart', 'diagnosis']
    },

    /* ---------------- 诊断状态/建议 ---------------- */
    {
      id: 'confidence', term: '置信度', aliases: ['可信度'],
      short: '这个诊断结果有多可信', how: '高=数据比较全；低=只能参考方向，建议补素材或补数据。',
      for_value: '本片诊断可信度：{value}。', score_kind: 'confidence',
      related: ['low_confidence', 'data_coverage'], used_in: ['diagnosis', 'overview']
    },
    {
      id: 'low_confidence', term: '低置信', aliases: ['低可信', '低置信度'],
      short: '数据不够，结论只能参考', how: '看到低置信标签时，先看缺了什么（口播/素材/指标），补齐后再判断。',
      for_value: '本片标为低置信：建议结合更多素材再看。', related: ['confidence', 'asr', 'data_coverage'], used_in: ['diagnosis', 'overview', 'badge']
    },
    {
      id: 'data_coverage', term: '数据覆盖', aliases: ['覆盖率', '完成度'],
      short: '有多少数据支撑这次诊断', how: '看口播、素材、指标三块是否齐全；缺一块结论就要打折扣。',
      for_value: '本片数据覆盖情况见诊断说明。', related: ['confidence', 'low_confidence'], used_in: ['diagnosis']
    },
    {
      id: 'segment_advice', term: '逐段建议', aliases: ['分段建议'],
      short: '每个时间段给一条具体改法', how: '按时间轴从上到下看：每段都有改前→改后和画面改法。',
      for_value: '本片逐段建议见下方卡片。', related: ['timeline_segment', 'before_after'], used_in: ['advice']
    },
    {
      id: 'evidence', term: '依据', aliases: ['为什么'],
      short: '这条建议是根据什么判断的', how: '展开“依据”可以看引用的台词、时间段和画面事实。',
      for_value: '本片建议的依据见卡片折叠区。', related: ['transcript_quote', 'keyframe'], used_in: ['advice']
    },
    {
      id: 'before_after', term: '改前改后', aliases: ['前后对比', '改写对比'],
      short: '原来的台词和改完的台词对照', how: '看改后是否更具体、有没有保留原意；按改后直接拍。',
      for_value: '本片每张建议卡都有改前→改后。', related: ['segment_advice', 'rewrite_draft'], used_in: ['advice']
    },
    {
      id: 'visual_fix', term: '画面改法', aliases: ['镜头建议', '拍摄建议'],
      short: '这一句建议画面怎么拍', how: '看景别、动作、道具和关键帧时机，照着补拍即可。',
      for_value: '本片建议卡里附画面改法。', related: ['keyframe', 'before_after'], used_in: ['advice']
    },
    {
      id: 'transcript_quote', term: '台词引用', aliases: ['原话引用'],
      short: '建议里引用的本片原话', how: '对照原话确认建议确实针对这条视频，而不是通用模板。',
      for_value: '本片逐段建议均引用对应台词。', related: ['transcript', 'evidence'], used_in: ['advice']
    },
    {
      id: 'rewrite_draft', term: '改写草稿', aliases: ['改写示例', '脚本草稿'],
      short: '按建议自动生成的一版新台词', how: '可以直接念，也可以按自己的说话习惯微调。',
      for_value: '本片改写草稿见建议卡。', related: ['before_after', 'segment_advice'], used_in: ['advice']
    },
    {
      id: 'diagnosis_overview', term: '诊断总览', aliases: ['诊断列表'],
      short: '所有视频的诊断结果一览', how: '看分数、档位、可信度和诊断时间；点一行进入详情。',
      for_value: '本页列出全部视频的最新诊断。', related: ['diagnosis_status', 'tier'], used_in: ['overview']
    },
    {
      id: 'diagnosis_status', term: '诊断状态', aliases: ['分析状态'],
      short: '这条视频诊断到哪一步', how: '待诊断/进行中/已完成/失败；失败可重试。',
      for_value: '本片诊断状态见列表行。', related: ['video_index', 'index_status'], used_in: ['overview', 'workspace']
    },
    {
      id: 'video_index', term: '素材索引', aliases: ['索引'],
      short: '把画面/口播/关键帧整理成一份清单', how: '索引完成后，诊断才能逐段引用台词和画面。',
      for_value: '本片素材索引已建立，可展开查看。', related: ['index_status', 'keyframe', 'asr'], used_in: ['workspace', 'diagnosis']
    },
    {
      id: 'index_status', term: '索引状态', aliases: ['拆解状态'],
      short: '素材整理进行到哪一步', how: '拆解中/索引完成/失败重试；完成后会自动进入诊断。',
      for_value: '本片索引状态见“我的视频”行。', related: ['video_index', 'diagnosis_status'], used_in: ['workspace']
    },
    {
      id: 'history_version', term: '历史版本', aliases: ['版本记录'],
      short: '同一条视频的多次诊断记录', how: '看每次的分数和问题变化，确认改进是否有效。',
      for_value: '本片历史版本见“历史对比”。', related: ['trend', 'compare'], used_in: ['diagnosis']
    },
    {
      id: 'ai_generated', term: 'AI 生成', aliases: ['AI 辅助'],
      short: '由 AI 辅助生成的内容', how: '参考即可；关键数字和活动信息以你的实际素材为准。',
      for_value: '带此标记的内容为 AI 生成，供参考。', related: ['offline_mode'], used_in: ['advice', 'chat']
    },
    {
      id: 'offline_mode', term: '离线模式', aliases: ['本地模式'],
      short: '没有配置 AI 也能使用的本地模式', how: '离线也能出诊断与建议，只是文字个性化会少一些。',
      for_value: '当前为离线模式，结论仍基于本片素材。', related: ['ai_generated'], used_in: ['diagnosis', 'chat']
    }
  ];

  /* ======================================================================
     指标通俗解释（I1–I9；客户语言，不出现内部方法名）
     ====================================================================== */
  var INDICATORS = [
    {
      id: 'I1', term: '短视频引流占比', aliases: ['视频引流占比', '视频XX%'],
      short: '直播间观众里有多少是短视频带来的', high: '说明视频很能带直播间流量', low: '说明视频对直播间流量的贡献偏小',
      example: '例如：视频XX% 越高，代表直播间观众里来自短视频的比例越大。'
    },
    {
      id: 'I2', term: '平台穿透率', aliases: ['穿透率'],
      short: '看到直播的人里有多少进了直播间', high: '说明直播间对平台曝光有吸引力', low: '说明直播间的承接吸引力偏弱',
      example: '例如：它看的是直播间本身吸不吸引人，不能单独用来判断视频好坏。'
    },
    {
      id: 'I3', term: '曝光进房效率', aliases: ['进房效率'],
      short: '视频曝光后有多少人点进了直播间', high: '说明视频的进房理由比较硬', low: '说明观众看完没有马上进房的动力',
      example: '例如：同样曝光量下，进房比例越高越省流量。'
    },
    {
      id: 'I4', term: '引流观看规模', aliases: ['观看规模'],
      short: '这条视频一共带来多少直播观看', high: '说明带来的观众量级大', low: '说明带来的观众量级偏小',
      example: '例如：它看的是“多少人”，要和“进房效率”一起看。'
    },
    {
      id: 'I5', term: '承接质量', aliases: ['停留转粉'],
      short: '观众进房后停留、互动得怎么样', high: '说明直播间接得住人', low: '说明进来的人没被留住',
      example: '例如：它更多反映直播间的承接，不全是视频的问题。'
    },
    {
      id: 'I6', term: '成交效率', aliases: ['转化效率'],
      short: '场次里成交效率高不高', high: '说明这场成交效率不错', low: '说明成交效率偏弱',
      example: '例如：它受场次大小和货盘影响，只作参考。'
    },
    {
      id: 'I7', term: '视频曝光量', aliases: ['曝光量'],
      short: '视频被平台推出去多少次', high: '说明视频被推得比较多', low: '说明视频曝光量偏小',
      example: '例如：曝光高不等于导流好，只说明看到的人多。'
    },
    {
      id: 'I8', term: '视频引导成交增量', aliases: ['成交增量'],
      short: '视频带来的额外成交有多少', high: '说明视频对成交有额外帮助', low: '说明视频对成交的额外帮助不明显',
      example: '例如：这项数据样本少，看到时先当作参考。'
    },
    {
      id: 'I9', term: '自然流量占比', aliases: ['自然占比'],
      short: '直播间观众里自然来的比例', high: '说明流量更自然、含金量更高', low: '说明付费流量占比可能偏高',
      example: '例如：自然占比高时，视频带来的流量更扎实。'
    }
  ];

  /* 四方向（内容侧，客户版） */
  var DIMENSIONS = [
    { id: 'dim_hook', term: '钩子方向', aliases: ['钩子维度'], short: '开头抓人的能力', high: '开头更容易留下目标观众', low: '开头容易让人划走', example: '例如：前 3 秒点名人群+具体问题。' },
    { id: 'dim_proof', term: '证明方向', aliases: ['证据维度'], short: '让人相信效果的能力', high: '观众更容易被说服', low: '观众容易半信半疑', example: '例如：上脸对比+具体参数。' },
    { id: 'dim_mechanism', term: '机制方向', aliases: ['权益维度'], short: '给出购买理由的能力', high: '现在下单的理由更足', low: '观众缺少马上行动的理由', example: '例如：赠品+价格锚点+限时。' },
    { id: 'dim_cta', term: '引导方向', aliases: ['CTA 维度'], short: '把人送进直播间的能力', high: '观众知道下一步去哪', low: '观众看完就划走', example: '例如：进房指令+时间+专属福利。' }
  ];
  /* 四效果方向（有指标时使用） */
  var EFFECT_DIMENSIONS = [
    { id: 'dim_share', term: '导流份额', aliases: ['D-A', '份额'], short: '视频在直播间流量里的贡献', high: '视频带来的观众占比高', low: '视频带来的观众占比偏低', example: '例如：直播间观众里短视频来的比例。' },
    { id: 'dim_efficiency', term: '引流效率', aliases: ['D-B', '效率'], short: '看到的人里有多少进了直播间', high: '内容承接更精准', low: '内容偏泛或进房理由弱', example: '例如：同样曝光，进房比例越高越好。' },
    { id: 'dim_scale', term: '规模与承接', aliases: ['D-C', '规模承接'], short: '引流规模与进房后承接', high: '人来了也能接住', low: '人来了没留住或没成交', example: '例如：观看规模与停留/成交一起看。' },
    { id: 'dim_flow', term: '流量能力', aliases: ['D-D', '曝光能力'], short: '视频自身被推出去的能力', high: '视频更容易被平台推出去', low: '视频曝光能力偏弱', example: '例如：曝光能力不等于导流效果。' }
  ];
  /* 因子分（内容侧 5 项） */
  var FACTORS = [
    { id: 'factor_hook', term: '钩子分', aliases: ['F1', 'F1_hook'], short: '开头抓人的分数', high: '开头表现强', low: '开头需要加强', example: '例如：前 3 秒人群+问题+结果。' },
    { id: 'factor_proof', term: '证明分', aliases: ['F2', 'F2_proof'], short: '证据充分度的分数', high: '证据比较扎实', low: '证据需要补', example: '例如：演示+对比+具体数字。' },
    { id: 'factor_mechanism', term: '机制分', aliases: ['F3', 'F3_mechanism'], short: '购买理由的分数', high: '理由比较充分', low: '理由偏单薄', example: '例如：赠品+价格+限时。' },
    { id: 'factor_visual', term: '画面分', aliases: ['F4', 'F4_visual'], short: '画面表现力的分数', high: '画面干净、产品清楚', low: '画面偏糙或产品看不清', example: '例如：光线、构图、产品特写。' },
    { id: 'factor_structure', term: '结构分', aliases: ['F5', 'F5_structure'], short: '段落完整与聚焦的分数', high: '结构完整、重点清楚', low: '段落缺失或卖点分散', example: '例如：开场-产品-证明-引导齐全。' }
  ];

  /* ======================================================================
     图表标题与读法
     ====================================================================== */
  var CHARTS = {
    radar: {
      title: '能力雷达', subtitle: '几个方向的强弱一眼看全',
      how_to_read: '越靠外越强；先看凹进去的那个方向，它通常是优先要补的。',
      hover_hint: '悬停看这个方向的定义和本片得分；点击可跳到对应建议。',
      empty_text: '暂无可画的维度数据；先完成诊断或补一条视频。', axis_note: '0–100 分；50 分左右是同类型的中位附近。'
    },
    dimension_bar: {
      title: '各方向得分', subtitle: '从高到低看，先补最低那条',
      how_to_read: '条越长分数越高；总分的短板通常出现在最短的那条。',
      hover_hint: '悬停看方向定义、本片值和一句解释。',
      empty_text: '暂无维度得分。', axis_note: '0–100 分。'
    },
    timeline_heat: {
      title: '时间段表现', subtitle: '按时间看哪段内容更有效',
      how_to_read: '颜色越暖表示这段相对表现越好；点击色块跳到对应画面。',
      hover_hint: '悬停看这一段的台词、画面和逐段建议。',
      empty_text: '暂无时间轴数据；等素材索引完成后再看。', axis_note: '按视频时间从左到右排列。'
    },
    keyframe_strip: {
      title: '关键画面', subtitle: '关键画面按时间排成一条',
      how_to_read: '点击任意关键帧，播放器会跳到那一刻，方便对照台词。',
      hover_hint: '悬停看时间点和这一帧对应的建议。',
      empty_text: '暂无关键帧；索引完成后会自动出现。', axis_note: '按时间从左到右。'
    },
    trend: {
      title: '变化趋势', subtitle: '和上一次诊断比变好还是变差',
      how_to_read: '先看分数变化，再看问题是否被改掉；连续下降要优先找原因。',
      hover_hint: '悬停看每次的分数、档位和主要问题。',
      empty_text: '暂无历史记录；重新诊断一次后就能对比。', axis_note: '按诊断时间从左到右。'
    }
  };

  /* ======================================================================
     建议卡文案规范（自然语言 + 时间 + 台词引用 + 改前→改后）
     ====================================================================== */
  var ADVICE_COPY = {
    fields: ['time_range', 'transcript', 'issue', 'before', 'after', 'visual_fix', 'expected'],
    required: ['time_range', 'issue', 'before', 'after'],
    time_format_hint: '时间写成「0–3s」「10–20s」这种区间，和视频时间轴一致。',
    tone: '像同事在旁边提醒：先说看到什么，再说怎么改，最后说改了有什么用。',
    statement_rules: [
      '每条建议必须引用本片具体内容：时间范围 + 原台词或画面事实。',
      '改法要具体到“这一句怎么说/这个镜头怎么拍”，不要只说“优化一下”。',
      '改前→改后要成对出现，改后可直接照着念。',
      '预计影响只写方向或区间，不承诺成交或具体效果。'
    ],
    banned_phrases: [
      '利益机制型补证明', '教程演示型结论前置', '效果证明型补机制', '真人种草型补证据',
      '剧情型落产品', '按四阶段优化', '建议补强钩子', '提升内容质量', '优化整体结构',
      '参考同类优秀案例', '按模板重拍'
    ],
    banned_internal_refs: [
      'references/', 'optimization_playbook', '[mm:ss]', 'transcript.segments', 'skill',
      'decompose', 'brief', '权重', '熵权', 'AHP', 'K1', 'K2', 'K3', 'K4', 'K5', 'K6',
      '模型版本', '案例库', '内部文档', '字段'
    ],
    good_example: {
      time_range: '10–20s',
      transcript: '“它上脸是这种奶油肌，很服帖。”',
      issue: '这段只说了妆效，没有给近景证明，观众只能听你说。',
      before: '它上脸是这种奶油肌，很服帖。',
      after: '看这里——同一光线，左边没上、右边上过；鼻翼和脸颊的差别你自己看。',
      visual_fix: '关键帧 12 的位置切近景，画面给到半边脸和鼻翼，光线保持一致。',
      expected: '观众更容易相信“服帖”这个说法。'
    },
    bad_example: {
      time_range: '',
      transcript: '',
      issue: '利益机制型补证明，按四阶段优化，参考 optimization_playbook.md。',
      before: '', after: '优化整体结构。', visual_fix: '', expected: '提升内容质量'
    }
  };

  /* ------------------------------------------------------------ 工具 */
  var PERCENT_BANDS = [
    { min: 80, label: '强', desc: '在同类里靠前' },
    { min: 60, label: '中上', desc: '高于中位' },
    { min: 40, label: '中位附近', desc: '和多数视频差不多' },
    { min: 20, label: '偏后', desc: '需要优先看这段' },
    { min: 0, label: '靠后', desc: '短板比较明显' }
  ];
  var DEI_BANDS = [
    { min: 67.04, label: '标杆区间', desc: '排在同类前面' },
    { min: 54.9, label: '中上', desc: '比多数同类好一些' },
    { min: 46.02, label: '中位附近', desc: '和多数同类差不多' },
    { min: 38.52, label: '偏弱', desc: '有明确短板' },
    { min: 0, label: '需要重点改', desc: '建议先补结构性问题' }
  ];
  var CONFIDENCE_BANDS = [
    { min: 80, label: '高', desc: '数据比较全' },
    { min: 60, label: '中', desc: '方向可参考' },
    { min: 40, label: '偏低', desc: '建议补素材/补数据' },
    { min: 0, label: '低', desc: '只作方向参考' }
  ];

  function pickBand(bands, value) {
    var v = Number(value);
    if (!isFinite(v)) { return null; }
    for (var i = 0; i < bands.length; i++) { if (v >= bands[i].min) { return bands[i]; } }
    return bands[bands.length - 1];
  }
  function cardToTip(c) {
    return {
      id: c.id, term: c.term, short: c.short, how: c.how,
      for_value: c.for_value, avoid_internal: (c.avoid_internal || INTERNAL_TERMS).slice(),
      aliases: (c.aliases || []).slice(), related: (c.related || []).slice(),
      used_in: (c.used_in || []).slice(), score_kind: c.score_kind || null
    };
  }
  function indicatorToTip(it) {
    return {
      id: it.id, term: it.term, short: it.short,
      how: '越高越好；' + it.high + '；越低则' + it.low + '。',
      for_value: it.example, avoid_internal: INTERNAL_TERMS.slice(),
      aliases: (it.aliases || []).slice(), related: ['indicator_score'], used_in: ['indicator_table', 'chart_tooltip'],
      score_kind: 'percentile', high: it.high, low: it.low, example: it.example
    };
  }
  function dimToTip(d) {
    return {
      id: d.id, term: d.term, short: d.short,
      how: '越高说明' + d.high + '；越低说明' + d.low + '。',
      for_value: d.example, avoid_internal: INTERNAL_TERMS.slice(),
      aliases: (d.aliases || []).slice(), related: ['dimension_score', 'radar'], used_in: ['radar', 'dimension_bar'],
      score_kind: 'percentile'
    };
  }
  function factorToTip(f) {
    return {
      id: f.id, term: f.term, short: f.short,
      how: '越高说明' + f.high + '；越低说明' + f.low + '。',
      for_value: f.example, avoid_internal: INTERNAL_TERMS.slice(),
      aliases: (f.aliases || []).slice(), related: ['dimension_score'], used_in: ['indicator_table', 'chart_tooltip'],
      score_kind: 'percentile'
    };
  }

  var ALIASES = {};
  function addAlias(key, id) {
    if (key == null) { return; }
    var k = String(key).trim();
    if (k && !ALIASES[k]) { ALIASES[k] = id; }
  }
  CARDS.forEach(function (c) {
    c.avoid_internal = INTERNAL_TERMS.slice();
    ALIASES[c.id] = c.id;
    (c.aliases || []).forEach(function (a) { addAlias(a, c.id); });
  });
  INDICATORS.forEach(function (it) {
    ALIASES[it.id] = it.id;
    (it.aliases || []).forEach(function (a) { addAlias(a, it.id); });
  });
  DIMENSIONS.concat(EFFECT_DIMENSIONS).forEach(function (d) {
    ALIASES[d.id] = d.id;
    (d.aliases || []).forEach(function (a) { addAlias(a, d.id); });
  });
  FACTORS.forEach(function (f) {
    ALIASES[f.id] = f.id;
    (f.aliases || []).forEach(function (a) { addAlias(a, f.id); });
  });

  function findByAlias(raw) {
    var key = String(raw == null ? '' : raw).trim();
    if (!key) { return null; }
    if (ALIASES[key]) { key = ALIASES[key]; }
    var arrays = [CARDS, INDICATORS, DIMENSIONS, EFFECT_DIMENSIONS, FACTORS];
    for (var a = 0; a < arrays.length; a++) {
      for (var i = 0; i < arrays[a].length; i++) {
        if (arrays[a][i].id === key) { return arrays[a][i]; }
      }
    }
    // 大小写不敏感 + 中文名匹配
    var lower = key.toLowerCase();
    for (var b = 0; b < arrays.length; b++) {
      for (var j = 0; j < arrays[b].length; j++) {
        var it = arrays[b][j];
        if (String(it.id).toLowerCase() === lower) { return it; }
        if (it.term === key) { return it; }
        if ((it.aliases || []).indexOf(key) >= 0) { return it; }
      }
    }
    return null;
  }

  /** 取术语卡（统一结构）；找不到返回 null */
  function tip(id) {
    var it = findByAlias(id);
    if (!it) { return null; }
    if (CARDS.indexOf(it) >= 0) { return cardToTip(it); }
    if (INDICATORS.indexOf(it) >= 0) { return indicatorToTip(it); }
    if (DIMENSIONS.indexOf(it) >= 0 || EFFECT_DIMENSIONS.indexOf(it) >= 0) { return dimToTip(it); }
    if (FACTORS.indexOf(it) >= 0) { return factorToTip(it); }
    return null;
  }

  /** 批量取（给 /api/diagnosis 的 glossary_ids 用） */
  function forIds(ids, opts) {
    var out = [], seen = {};
    (ids || []).forEach(function (id) {
      var t = tip(id);
      if (t && !seen[t.id]) { seen[t.id] = 1; out.push(t); }
    });
    if (opts && opts.includeValue) { /* 由调用方自行补充 valueText */ }
    return out;
  }

  /** 本片值解释：{value, band, text}；非分数卡返回 static 文本 */
  function explain(id, value) {
    var t = tip(id);
    if (!t) { return null; }
    var bands = null;
    if (t.score_kind === 'dei') { bands = DEI_BANDS; }
    else if (t.score_kind === 'confidence') { bands = CONFIDENCE_BANDS; }
    else if (t.score_kind === 'percentile') { bands = PERCENT_BANDS; }
    var v = Number(value);
    if (!bands || !isFinite(v)) {
      return { id: t.id, value: isFinite(v) ? v : null, band: null, text: t.for_value.replace(/\{value\}/g, isFinite(v) ? v : '—') };
    }
    var band = pickBand(bands, v);
    return {
      id: t.id, value: v, band: band,
      text: t.for_value.replace(/\{value\}/g, v).replace(/\{band\}/g, band.label + '（' + band.desc + '）')
    };
  }

  function chartCopy(type) { return CHARTS[type] || null; }
  function chartTypes() { return Object.keys(CHARTS); }

  /** 生成自然语言建议卡（含时间、引用、改前改后） */
  function formatAdviceCard(card) {
    var c = card || {};
    var time = c.time_range || '';
    var quote = c.transcript ? '“' + c.transcript + '”' : '';
    var issue = c.issue || '';
    var before = c.before || '';
    var after = c.after || '';
    var visual = c.visual_fix || '';
    var expected = c.expected || '';
    var text = '';
    if (time) { text += time + '：'; }
    if (quote) { text += '你说的' + quote + '，'; }
    if (issue) { text += issue; }
    if (before || after) { text += ' 建议把「' + before + '」改成「' + after + '」。'; }
    if (visual) { text += ' 画面：' + visual; }
    if (expected) { text += ' 预计：' + expected; }
    return {
      time_range: time, transcript: c.transcript || '', issue: issue,
      before: before, after: after, visual_fix: visual, expected: expected,
      text: text.replace(/\s+/g, ' ').trim()
    };
  }

  /** 检查建议卡是否符合客户文案规范 */
  function validateAdviceCard(card) {
    var issues = [];
    var c = card || {};
    ADVICE_COPY.required.forEach(function (k) {
      if (!c[k] || !String(c[k]).trim()) { issues.push('缺少 ' + k); }
    });
    if (c.time_range && !/^\d+(\.\d+)?\s*[–-]\s*\d+(\.\d+)?\s*s$/.test(String(c.time_range))) {
      issues.push('时间范围格式应为「0–3s / 10–20s」');
    }
    if (c.before && c.after && c.before === c.after) { issues.push('改前和改后不能相同'); }
    if (!c.transcript && !c.visual_fix) { issues.push('至少要有台词引用或画面事实'); }
    var all = [c.issue, c.before, c.after, c.visual_fix, c.expected, c.transcript].filter(Boolean).join(' ');
    var bad = checkAdviceText(all);
    bad.hits.forEach(function (h) { issues.push('含' + (h.type === 'banned_phrase' ? '套路句' : '内部引用') + '：' + h.matched); });
    return { ok: issues.length === 0, issues: issues };
  }

  /** 检查一段建议文字：套路句 / 内部引用；返回 {ok, hits:[{type,matched,index}]} */
  function checkAdviceText(text) {
    var src = String(text == null ? '' : text);
    var hits = [];
    function scan(list, type) {
      list.forEach(function (word) {
        var from = 0;
        while (from <= src.length - word.length) {
          var idx = src.indexOf(word, from);
          if (idx < 0) { break; }
          hits.push({ type: type, matched: word, index: idx });
          from = idx + word.length;
        }
      });
    }
    scan(ADVICE_COPY.banned_phrases, 'banned_phrase');
    scan(ADVICE_COPY.banned_internal_refs, 'internal_ref');
    hits.sort(function (a, b) { return a.index - b.index; });
    return { ok: hits.length === 0, hits: hits };
  }

  /** 扫描客户文案中的内部词 */
  function auditText(text) {
    var src = String(text == null ? '' : text);
    var hits = [];
    INTERNAL_TERMS.forEach(function (word) {
      var from = 0;
      while (from <= src.length - word.length) {
        var idx = src.indexOf(word, from);
        if (idx < 0) { break; }
        hits.push({ term: word, index: idx });
        from = idx + word.length;
      }
    });
    var adv = checkAdviceText(src);
    if (adv.hits.length) { hits = hits.concat(adv.hits.map(function (h) { return { term: h.matched, index: h.index, type: h.type }; })); }
    hits.sort(function (a, b) { return a.index - b.index; });
    return { ok: hits.length === 0, hits: hits };
  }

  /** 把内部词替换成客户话术（幂等） */
  function safeText(text) {
    var src = String(text == null ? '' : text);
    var keys = Object.keys(CUSTOMER_WORDING).sort(function (a, b) { return b.length - a.length; });
    keys.forEach(function (k) { src = src.split(k).join(CUSTOMER_WORDING[k]); });
    return src;
  }
  function isCustomerSafe(text) { return auditText(text).ok; }

  function stats() {
    var kinds = {};
    CARDS.forEach(function (c) { var k = c.score_kind || 'none'; kinds[k] = (kinds[k] || 0) + 1; });
    return {
      cards: CARDS.length, indicators: INDICATORS.length,
      dimensions: DIMENSIONS.length, effectDimensions: EFFECT_DIMENSIONS.length,
      factors: FACTORS.length, charts: Object.keys(CHARTS).length,
      aliases: Object.keys(ALIASES).length,
      scoreCards: kinds, adviceRules: ADVICE_COPY.statement_rules.length
    };
  }

  function validate() {
    var errors = [], warnings = [];
    if (CARDS.length < 30) { errors.push('术语卡不足 30 条：' + CARDS.length); }
    var ids = {}, terms = {};
    CARDS.forEach(function (c) {
      ['id', 'term', 'short', 'how', 'for_value'].forEach(function (k) {
        if (!c[k] || !String(c[k]).trim()) { errors.push((c.id || '?') + ' 缺少字段 ' + k); }
      });
      if (c.id && ids[c.id]) { errors.push('id 重复：' + c.id); }
      ids[c.id] = 1;
      if (c.term && terms[c.term]) { warnings.push('term 重复：' + c.term); }
      terms[c.term] = 1;
      if (c.short && String(c.short).length > 24) { errors.push(c.id + ' short 超过 24 字：' + String(c.short).length); }
      var customerText = [c.term, c.short, c.how, c.for_value].join(' ');
      var audit = auditText(customerText);
      if (!audit.ok) {
        errors.push(c.id + ' 客户文案含内部词/套路句：' + audit.hits.map(function (h) { return h.term; }).join('/'));
      }
      if (!Array.isArray(c.avoid_internal) || !c.avoid_internal.length) { errors.push(c.id + ' 缺少 avoid_internal'); }
    });
    // 指标/维度/因子
    ['I1', 'I2', 'I3', 'I4', 'I5', 'I6', 'I7', 'I8', 'I9'].forEach(function (id) {
      if (!INDICATORS.some(function (x) { return x.id === id; })) { errors.push('缺少指标解释：' + id); }
    });
    INDICATORS.forEach(function (it) {
      if (String(it.short).length > 24) { errors.push(it.id + ' short 超过 24 字'); }
      if (!auditText([it.term, it.short, it.high, it.low, it.example].join(' ')).ok) { errors.push(it.id + ' 含内部词'); }
    });
    if (DIMENSIONS.length !== 4) { errors.push('内容四方向应为 4 个'); }
    if (EFFECT_DIMENSIONS.length !== 4) { errors.push('效果四方向应为 4 个'); }
    if (FACTORS.length !== 5) { errors.push('因子分应为 5 个'); }
    // 图表
    ['radar', 'dimension_bar', 'timeline_heat', 'keyframe_strip', 'trend'].forEach(function (k) {
      var c = CHARTS[k];
      if (!c || !c.title || !c.how_to_read) { errors.push('缺少图表文案：' + k); }
      if (c && !auditText([c.title, c.subtitle, c.how_to_read, c.hover_hint, c.axis_note].join(' ')).ok) {
        errors.push('图表文案含内部词：' + k);
      }
    });
    // 建议规范
    if (!ADVICE_COPY.banned_phrases.length) { errors.push('缺少套路句黑名单'); }
    if (!ADVICE_COPY.banned_internal_refs.length) { errors.push('缺少内部引用黑名单'); }
    if (!validateAdviceCard(ADVICE_COPY.good_example).ok) { errors.push('好例未通过建议卡规范：' + validateAdviceCard(ADVICE_COPY.good_example).issues.join('；')); }
    if (validateAdviceCard(ADVICE_COPY.bad_example).ok) { errors.push('坏例不应通过建议卡规范'); }
    // 冒烟
    try {
      if (!tip('dei') || !tip('I1') || !tip('D-A') || !tip('S2') || !tip('F2')) { errors.push('tip 别名解析失败'); }
      var ex = explain('dei', 55.81);
      if (!ex || !ex.band || ex.text.indexOf('55.81') < 0) { errors.push('explain 分数解释失败'); }
      var fmt = formatAdviceCard(ADVICE_COPY.good_example);
      if (!fmt.text || fmt.text.indexOf('10–20s') < 0 || fmt.text.indexOf('建议把') < 0) { errors.push('建议卡格式化失败'); }
      if (!checkAdviceText(ADVICE_COPY.bad_example.issue).hits.length) { errors.push('套路句检测失败'); }
      if (safeText('模型权重与 skill').indexOf('权重') >= 0) { errors.push('safeText 未替换内部词'); }
    } catch (e) { errors.push('冒烟失败：' + e.message); }
    return { ok: errors.length === 0, errors: errors, warnings: warnings, stats: stats(), version: VERSION };
  }

  function toJSON() {
    return {
      schema_version: VERSION, updated_at: UPDATED_AT,
      note: 'Round7 客户术语卡/指标解释/图表读法/建议规范；客户可见文案不含内部词。',
      internal_terms: INTERNAL_TERMS.slice(),
      customer_wording: CUSTOMER_WORDING,
      cards: CARDS.map(cardToTip),
      indicators: INDICATORS.map(indicatorToTip),
      dimensions: DIMENSIONS.map(dimToTip),
      effect_dimensions: EFFECT_DIMENSIONS.map(dimToTip),
      factors: FACTORS.map(factorToTip),
      charts: CHARTS,
      advice: ADVICE_COPY,
      aliases: ALIASES,
      stats: stats()
    };
  }

  return {
    version: VERSION, updatedAt: UPDATED_AT,
    internalTerms: INTERNAL_TERMS,
    customerWording: CUSTOMER_WORDING,
    cards: CARDS,
    indicators: INDICATORS,
    dimensions: DIMENSIONS,
    effectDimensions: EFFECT_DIMENSIONS,
    factors: FACTORS,
    charts: CHARTS,
    advice: ADVICE_COPY,
    aliases: ALIASES,
    get: tip,
    tip: tip,
    forIds: forIds,
    explain: explain,
    chartCopy: chartCopy,
    chartTypes: chartTypes,
    formatAdviceCard: formatAdviceCard,
    validateAdviceCard: validateAdviceCard,
    checkAdviceText: checkAdviceText,
    auditText: auditText,
    safeText: safeText,
    isCustomerSafe: isCustomerSafe,
    stats: stats,
    validate: validate,
    toJSON: toJSON
  };
});
