/* =============================================================================
   LIVEFLOW Quant Studio · content/glossary.js
   术语词典（v1.0.0）· 面向商家/运营的「不删术语、只加通俗解释」内容层
   -----------------------------------------------------------------------------
   设计原则（产品架构 v1.1 §3）：
   1) 所有指标/术语都不删除，只在鼠标悬停/点击时给「一句话通俗定义 + 怎么判断
      好坏 + 类比 + 专业补充（折叠）」；
   2) basic  = 商家/运营默认可见的通俗层；
      advanced = 专业层（熵权/EB/PLS 等），在「进阶」折叠里展示；
   3) 本文件是纯数据 + 纯函数模块，零外部依赖，可被 index.html 直接 <script> 引入，
      也可被 node 直接 require 做自检（module.exports 兼容）。
   导出：window.GLOSSARY（也挂 window.GLOSSARY.terms）
   数据口径：daoliu-quant v2.0.0-frozen（model_spec_v2.json）
   ========================================================================== */
(function (root, factory) {
  'use strict';
  var api = factory();
  root.GLOSSARY = api;
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  var VERSION = '1.0.0';
  var MODEL_VERSION = '2.0.0-frozen';
  var UPDATED_AT = '2026-11-06';

  function escapeHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  /* ======================================================================
     词典条目
     字段：id / term / aliases / level(basic|advanced) / category /
           short(一句话通俗定义) / judgement(怎么判断好坏) /
           analogy(类比或示例) / pro(专业补充，进阶) / readTemplate(本视频值解释模板)
           related(相关术语 id) / dims(相关维度) / usage(使用位置)
     ====================================================================== */
  var terms = [
    {
      id: 'y_share', term: '短视频引流占比（视频XX%）', aliases: ['短视频引流占比', '视频XX%', '视频引流占比', 'I1 短视频引流占比'],
      level: 'basic', category: '核心指标',
      short: '直播间观众里，有多少人是被短视频带进来的——就是平台列表上那个「视频 XX%」的胶囊。',
      judgement: '15% 是行业常用的健康参考线（非官方硬标准），本项目样本大致在 14%–56%。只能和同品类、同批次比，不要跨品类直接比大小。',
      analogy: '像一家店的客流来源占比：短视频是其中一条引流渠道，这条渠道贡献了多少进店的人。',
      pro: 'Y = 短视频带来的直播观看人次 / 直播总观看人次；第三方口径通常含投放（千川/随心推），高占比可能是买来的，要结合付费占比 I9 看「含金量」。本模型的主目标就是它（I1）。',
      readTemplate: '本视频「视频引流占比」为 {value}%{pctText}。',
      related: ['dei', 'i9_natural', 'paid_ratio', 'l1'], dims: ['D-A'], usage: ['metric', 'chart', 'l1']
    },
    {
      id: 'dei', term: 'DEI（导流效果指数）', aliases: ['DEI', '导流效果指数', '综合指数'],
      level: 'basic', category: '核心指标',
      short: '把一条视频的导流效果综合成一个 0–100 的分：分数越高，说明它在同类样本里越能把人带进直播间。',
      judgement: '50 分上下是参考样本的中位水平；67 分以上属前 20%（S 档）。请记住它是「多因子综合测量」，不是成交/ROI 预测。',
      analogy: '像体检报告的「综合健康分」：各项指标加权后给一个总分，但还要看单项哪个拖后腿。',
      pro: 'DEI = Σ_d W_{d|k,intent}·Z_d（主口径：类别/意图条件化权重）；DEI_global 为全局权重参考值，不用于分档；冻结阈值 S≥67.04 / A≥54.90 / B≥46.02 / C≥38.52（n=35）。',
      readTemplate: '本视频 DEI = {score}，落在 {tierLabel}（{tierHint}）。',
      related: ['dei_global', 'dei_valid', 'tier_system', 'confidence', 'sensitivity'], dims: [], usage: ['tier', 'chart', 'l1']
    },
    {
      id: 'dei_global', term: 'DEI_global（全局权重版）', aliases: ['DEI_global', '全局权重 DEI'],
      level: 'advanced', category: '核心指标',
      short: '用「全样本统一权重」算出来的对照分，用来对比「按内容类别调权重」的影响。',
      judgement: '和主口径 DEI 的差值一般很小（冻结样本最大差 6.46 分）。它只作口径对照，不用于对外分档。',
      analogy: '同一份考卷用两套评分标准：主口径是「按班级排名」，全局版是「按年级排名」。',
      pro: 'W_d 冻结值 0.4025 / 0.2670 / 0.2209 / 0.1096；报告里只作为敏感性/对照展示。',
      related: ['dei', 'class_weight'], dims: [], usage: ['advanced']
    },
    {
      id: 'dei_valid', term: '有效 DEI（DEI_valid）', aliases: ['有效 DEI', 'DEI_valid', '有效性'],
      level: 'basic', category: '核心指标',
      short: '这个 DEI 分数「作不作数」：必须有份额维度的数据、且覆盖率够高，才算有效。',
      judgement: '覆盖率 ≥0.75 且份额维度可用才算有效；本数据集 54 条里只有 35 条有效。无效样本只给诊断和代理分，不给总分结论。',
      analogy: '体检缺了最关键的一项，报告只能标「不完整」，不能下「健康」结论。',
      pro: 'DEI_valid =（份额维度可用）且 coverage≥0.75；无效样本标 missing/低置信，不得用于排名或考核。',
      readTemplate: '本视频 DEI 有效：{validText}。',
      related: ['dei', 'coverage', 'missing_indicator'], dims: [], usage: ['l1', 'metric']
    },
    {
      id: 'coverage', term: '覆盖率（coverage）', aliases: ['coverage', '覆盖率', '数据覆盖'],
      level: 'basic', category: '数据质量',
      short: '这条视频「有多少数据支撑」：四个维度里，实际有数据的权重加起来占多少。',
      judgement: '≥0.75 才算信息够用；覆盖越低越应该少下结论。看到「代理/缺失」标记时，结论要打折。',
      analogy: '拼图拼了多少块——缺的块越多，越不能说「看清了全貌」。',
      pro: 'coverage = 可用维度权重之和；缺失指标在维度内按可用权重重新归一化；全代理（proxy_only）时置信度再乘 0.65。',
      readTemplate: '数据覆盖率 {value}（{verdict}）。',
      related: ['dei_valid', 'missing_indicator', 'confidence', 'content_proxy'], dims: [], usage: ['metric', 'chart']
    },
    {
      id: 'confidence', term: '置信度', aliases: ['confidence', '置信水平'],
      level: 'basic', category: '数据质量',
      short: '这个结论「有多可信」——不是对错，而是数据够不够、口径稳不稳。',
      judgement: 'high（≥0.8）可下结论；0.5–0.8 方向可参考、幅度别当真；<0.5 只作参考，需要人工复核。',
      analogy: '天气预报的「降水概率」：80% 不代表必下雨，但值得带伞。',
      pro: 'confidence = coverage × 代理惩罚（全代理 ×0.65）× 缺失维度惩罚（每维 −0.08）；类别低置信/双标签也会打折。',
      readTemplate: '本结论置信度 {value}（{label}）：{plain}。',
      related: ['coverage', 'dei_valid', 'sensitivity'], dims: [], usage: ['l1', 'metric']
    },
    {
      id: 'sensitivity', term: '敏感性（权重扰动区间）', aliases: ['敏感性', '权重敏感性', '±20% 区间'],
      level: 'basic', category: '数据质量',
      short: '把权重上下调 20% 后再算一遍，看 DEI 会变多少——变化越小，结论越稳。',
      judgement: '区间窄（±2 分内）且没有跨档，分档结论可以放心用；如果跨了档，就要写成「A/B 之间，取决于权重口径」。',
      analogy: '体重秤换个站位读数差多少——差得少才敢相信读数。',
      pro: '逐维权重 ±20% 网格共 8 个情景，报告 min/max/max_delta；冻结表 16 情景 Kendall τ∈[0.892, 0.950]。',
      readTemplate: '权重 ±20% 扰动下，本视频 DEI 区间为 {min}–{max}（{crossText}）。',
      related: ['confidence', 'weight', 'dei'], dims: [], usage: ['l1', 'metric']
    },
    {
      id: 'tier_system', term: '分档（S/A/B/C/D）', aliases: ['分档', 'S/A/B/C/D', '档位'],
      level: 'basic', category: '分档',
      short: '按 DEI 把视频分成五档，用商家听得懂的话说就是：标杆样板 / 值得投放 / 及格线 / 需要优化 / 建议重做。',
      judgement: 'S 不代表「能爆」，D 也不代表「没救」——它只是这条视频在同类参考样本里的相对位置；跨档要结合数据覆盖率一起看。',
      analogy: '班级排名分档：说明相对位置，不是绝对能力标签。',
      pro: '冻结阈值：S≥67.04 / A≥54.90 / B≥46.02 / C≥38.52 / D<38.52（n=35，DEI_class 口径）。v1 内容评分另有阈值，两个分数不可直接比较。',
      related: ['tier_s', 'tier_a', 'tier_b', 'tier_c', 'tier_d', 'dei'], dims: [], usage: ['tier', 'badge']
    },
    {
      id: 'tier_s', term: 'S 档 · 标杆样板', aliases: ['S 档', '标杆样板', 'S-标杆'],
      level: 'basic', category: '分档',
      short: '同类里排前 20%，可以当「样板视频」来拆：它哪里做对了，照着学结构。',
      judgement: 'DEI≥67.04。重点看它靠哪个维度拉高、有没有投放/大场因素；价格和赠品话术不能照抄，要按自己货盘改。',
      analogy: '班里的尖子生：方法值得学，但不代表每道题都适合你。',
      pro: '参考样本中约 10/35 属 S 档；S 档也要看 D-D（流量能力）是否靠曝光硬撑，以及覆盖率是否完整。',
      related: ['tier_system', 'dei'], dims: [], usage: ['tier', 'badge']
    },
    {
      id: 'tier_a', term: 'A 档 · 值得投放', aliases: ['A 档', '值得投放', 'A-优秀'],
      level: 'basic', category: '分档',
      short: '同类里中上水平，结构基本成立；把 1–2 个短板补上，就有机会进 S。',
      judgement: 'DEI 54.90–67.04。优先看最低的那个维度——通常补短板比继续堆强项更划算。',
      analogy: '考试 80 分档：整体不错，错题集中在一个知识点。',
      pro: '参考样本中约 12/35 属 A 档；A→S 的常见路径是补 CTA 机制或证明力，而不是加预算买曝光。',
      related: ['tier_system', 'dei'], dims: [], usage: ['tier', 'badge']
    },
    {
      id: 'tier_b', term: 'B 档 · 及格线', aliases: ['B 档', '及格线', 'B-合格'],
      level: 'basic', category: '分档',
      short: '同类中位水平：能跑，但没明显优势，属于「改一改就有效」的性价比区间。',
      judgement: 'DEI 46.02–54.90。重点检查导流链路（机制+进房引导）是否完整、证明是否可验证。',
      analogy: '及格线附近的卷子：不是不会，是几个关键步骤没写清。',
      pro: '参考样本中约 11/35 属 B 档；B 档最怕「四阶段都有一点、都不扎实」，建议先补导流链路再谈提升。',
      related: ['tier_system', 'dei'], dims: [], usage: ['tier', 'badge']
    },
    {
      id: 'tier_c', term: 'C 档 · 需要优化', aliases: ['C 档', '需要优化', 'C-偏弱'],
      level: 'basic', category: '分档',
      short: '低于同类中位，通常有一个明确短板在拖后腿；先修短板，别急着加量投放。',
      judgement: 'DEI 38.52–46.02。先定位最低维度，再检查导流意图是不是「无指令/只挂车」。修完再复测。',
      analogy: '车能开但有个轮胎漏气：先补胎，不是猛踩油门。',
      pro: '参考样本中约 12/35 属 C 档；C 档常见「证明或机制有一项缺失 + CTA 偏弱」，优先 P0 级改法。',
      related: ['tier_system', 'dei'], dims: [], usage: ['tier', 'badge']
    },
    {
      id: 'tier_d', term: 'D 档 · 建议重做', aliases: ['D 档', '建议重做', 'D-待优化'],
      level: 'basic', category: '分档',
      short: '同类后 20%，多半是结构性问题（导流链路断裂、证明缺失）；与其小修，不如按四阶段重搭。',
      judgement: 'DEI<38.52。先确认不是数据缺失造成的「假低分」（看 coverage 和 flags），确认后按「证明+进房」两件事重做。',
      analogy: '地基没打好：刷墙没用，得重砌。',
      pro: '参考样本中约 9/35 属 D 档；重做顺序建议 S2 产品证明 → S3 机制 → S4 进房指令，不要先改钩子。',
      related: ['tier_system', 'dei'], dims: [], usage: ['tier', 'badge']
    },
    {
      id: 'v1_score', term: 'v1 内容评分', aliases: ['v1 分', '内容评分卡', '1.0-frozen'],
      level: 'basic', category: '核心指标',
      short: '老版本只看「钩子 + 画面」两个维度的 0–100 分，衡量内容本身有多能导流。',
      judgement: 'v1 阈值 S≥80.3 / A≥73.2 / B≥67.4 / C≥64.7。v1 高不等于 v2 DEI 高：一个看内容，一个看多因子效果，不能互相换算。',
      analogy: '一个只看食材新鲜度，一个看整桌菜的综合评价。',
      pro: 'v1 = 0.80×钩子力 + 0.20×画面说服力；保留为 engine=v1 兼容模式与份额侧最简基线（L1 ρ=0.536）。',
      readTemplate: 'v1 内容评分为 {score}（{tier}）——它衡量「内容导流潜力」，不是多因子效果。',
      related: ['engine', 'dei', 'v_text_consistency'], dims: [], usage: ['chart', 'metric']
    },
    {
      id: 'engine', term: '双引擎（v1 / v2）', aliases: ['engine', 'v1/v2', '评分引擎'],
      level: 'basic', category: '核心指标',
      short: '产品里有两套评分：v1 内容评分卡、v2 多因子 DEI；报告必须标明用的是哪一套。',
      judgement: '看分数旁是否标注 engine / model_version。两套分数并列展示可以，拿来比大小不行。',
      analogy: '两把不同的尺子：都能量长度，刻度不一样。',
      pro: 'engine=v1（内容导流力排序）/ engine=v2（多因子测量）；v2 在无实测指标时回退内容代理并标低置信（DEI_PROXY_ONLY 语义）。',
      related: ['v1_score', 'dei', 'calibration_status'], dims: [], usage: ['advanced']
    },
    {
      id: 'calibration_status', term: '校准状态（provisional / frozen）', aliases: ['校准状态', 'provisional', 'frozen'],
      level: 'advanced', category: '数据质量',
      short: '说明这套权重/阈值有没有经过数据校准：provisional 是临时口径，frozen 是已冻结、可复算的定版。',
      judgement: '对外引用分数必须同时写明校准状态；provisional 时期别把分数用于预算分配或 KPI 考核。',
      analogy: '「试用版说明书」和「定稿版说明书」的区别。',
      pro: 'v2.0.0-frozen：权重/阈值由 Lead 冻结、结果可复算；但「内容→DEI」仍为弱证据（PLS Q²≤0），禁用 DEI 宣称成交预测。',
      related: ['frozen', 'dei', 'engine'], dims: [], usage: ['advanced']
    },
    {
      id: 'dim_da', term: '导流份额（D-A）', aliases: ['D-A', '导流份额'],
      level: 'basic', category: '效果维度',
      short: '四个效果维度之一：这条视频在直播间流量结构里贡献了多少「份额」。',
      judgement: '0–100 百分位，越高说明在同类里带进来的观众占比越高。它是主 KPI，但含投放，要结合 I9 自然流量看含金量。',
      analogy: '一家店的总客流里，这条渠道贡献的占比。',
      pro: 'D-A 权重冻结约 0.40（类内 0.35–0.46）；指标 I1 0.832 + I9 0.168；与 D-B 效率构念相反，故分开建模。',
      readTemplate: '导流份额 {score} 分：{position}。',
      related: ['dei', 'y_share', 'i9_natural', 'dim_db'], dims: ['D-A'], usage: ['chart', 'radar']
    },
    {
      id: 'dim_db', term: '引流效率（D-B）', aliases: ['D-B', '引流效率'],
      level: 'basic', category: '效果维度',
      short: '四个效果维度之二：看到视频的人里，有多少真的进了直播间。',
      judgement: '高 = 内容承接精准；低 = 内容偏泛或缺少进房理由。「份额大但效率低」是常见的「大场稀释」，不要只盯份额。',
      analogy: '传单发出去 1000 份，有多少人真的进店。',
      pro: 'D-B = 0.314×I2 穿透率 + 0.686×I3 进房效率（维度权重冻结 0.267）；与 D-A 的负相关被显式建模。',
      readTemplate: '引流效率 {score} 分：{position}。',
      related: ['dei', 'i2_penetration', 'i3_entry', 'dim_da'], dims: ['D-B'], usage: ['chart', 'radar']
    },
    {
      id: 'dim_dc', term: '规模与承接（D-C）', aliases: ['D-C', '规模与承接', '规模承接'],
      level: 'basic', category: '效果维度',
      short: '四个效果维度之三：引流来的观看规模，以及进房后留不留得住、转不转粉、成不成单。',
      judgement: '规模大但承接差 = 「人来了留不住」。这条低，不全是视频的锅，也要看直播承接与货盘。',
      analogy: '餐厅把客人请进来了，但没人点菜、留不住。',
      pro: 'D-C = 0.451×I4 + 0.242×I5 + 0.242×I6 + 0.065×I8（维度权重 0.2209）；I5 仅 24 条覆盖，缺失即降 coverage。',
      readTemplate: '规模与承接 {score} 分：{position}。',
      related: ['dei', 'i4_scale', 'i5_retention', 'i6_conversion', 'i8_sales_lift'], dims: ['D-C'], usage: ['chart', 'radar']
    },
    {
      id: 'dim_dd', term: '流量能力（D-D）', aliases: ['D-D', '内容流量能力', '流量能力'],
      level: 'basic', category: '效果维度',
      short: '四个效果维度之四：视频自身的曝光能力（能不能被平台推出去）。它是控制项，不是导流结果。',
      judgement: '曝光高不代表导流好（样本里曝光与导流弱相关）；低权重，只用来解释「是不是曝光不够」。',
      analogy: '店面人流量 vs 进店率：人流大不等于会买。',
      pro: 'D-D = I7 曝光 log10，权重仅 0.1096；I7 永远不是导流 Y；6 条曝光<1000 的样本已按无效剔除。',
      readTemplate: '流量能力 {score} 分：{position}。',
      related: ['dei', 'i7_exposure'], dims: ['D-D'], usage: ['chart', 'radar']
    },
    {
      id: 'dei_content', term: '内容评估口径 DEI', aliases: ['内容评估', '内容口径', 'DEI_content', 'content DEI'],
      level: 'basic', category: '核心指标',
      short: '在还没有实测数据（播放/进房/成交截图）时，用内容侧的钩子、证明、机制、画面、结构估出来的 DEI。',
      judgement: '它只说明「这条内容有多大的导流潜力」，不能当真实效果。看到「内容评估」标签时，把结论当参考、别当考核指标。',
      analogy: '做菜前按菜谱估「这道菜应该好吃」，和真正端上桌让客人打分是两回事。',
      pro: '由内容因子 F1–F5 → 维度代理分构成，标 DEI_PROXY_ONLY 语义；全代理时置信度×0.65；内容→综合 DEI 的 NIPALS-PLS Q²≤0，因此只能弱解释、不能稳定预测。',
      readTemplate: '当前为内容评估口径（无实测指标）：DEI {score} 只表示内容导流潜力，置信度 {value}。',
      related: ['dei', 'dei_measured', 'content_proxy'], dims: [], usage: ['l1', 'tier', 'metric']
    },
    {
      id: 'dei_measured', term: '实测校准口径 DEI', aliases: ['实测校准', '实测口径', 'DEI_measured', 'measured DEI'],
      level: 'basic', category: '核心指标',
      short: '有真实效果数据（短视频引流占比、进房效率、承接/成交截图等）时，按指标算出来的 DEI。',
      judgement: '比内容评估更硬，但仍要满足覆盖率≥0.75 才有效；有「实测校准」标签时，优先拿它做同批次比较，仍不能预测成交。',
      analogy: '客人已经吃完打分（实测），比厨师自己预估（内容评估）可信，但也只代表这一桌。',
      pro: '以 I1–I9 实测/代理融合（blend，7:3）构成维度 Z_d；coverage=Σ可用维度权重，<0.75 标无效；与内容评估口径不可直接比大小。',
      readTemplate: '当前为实测校准口径：DEI {score}（coverage {coverage}，{validText}）。',
      related: ['dei', 'dei_content', 'coverage', 'dei_valid'], dims: [], usage: ['l1', 'tier', 'metric']
    },
    {
      id: 'dimension_score', term: '维度分（Z_d）', aliases: ['Z_d', '维度分', '维度得分'],
      level: 'basic', category: '效果维度',
      short: '把一个维度下所有指标按权重合成 0–100 的分，就是雷达图上的一个角。',
      judgement: '某维 ≥70 算强，45–70 中等，<45 是明显短板（都是相对同类样本的百分位）。看雷达图先找「凹进去的那个角」。',
      analogy: '单科成绩：百分位越高越靠前。',
      pro: 'Z_d = 100 × Σ w_j·P(I_j)，P 为全局百分位；指标缺失时维度内重新归一化；source 必须标 measured / proxy / blend。',
      readTemplate: '该维度分 {score}：{position}。',
      related: ['dim_da', 'dim_db', 'dim_dc', 'dim_dd', 'content_proxy', 'blend'], dims: [], usage: ['chart', 'radar']
    },
    {
      id: 'i2_penetration', term: '平台穿透率（I2）', aliases: ['I2', '穿透率', '平台穿透率'],
      level: 'basic', category: '效果指标',
      short: '直播间对平台给的曝光有多大吸引力——看到直播的人里，进了多少。',
      judgement: '它和「短视频引流占比」不是一回事，方向甚至可能相反：穿透率高常来自大场/投放，不代表视频导流强。禁止把穿透率单独当「导流好坏」。',
      analogy: '门头把人吸进来的能力，跟「人是哪个渠道介绍来的」是两件事。',
      pro: 'I2 = 直播观看人次 / 直播曝光；总权重 0.314×0.267=0.0838≤0.10（刻意压低）；B 批 xlsx 实际口径就是穿透率，不能当 Y。',
      readTemplate: '平台穿透率子分 {score}：{position}（注意它不参与「导流好坏」的单指标结论）。',
      related: ['dim_db', 'i3_entry', 'y_share'], dims: ['D-B'], usage: ['metric', 'chart']
    },
    {
      id: 'i3_entry', term: '曝光进房效率（I3）', aliases: ['I3', '曝光进房效率', '进房效率'],
      level: 'basic', category: '效果指标',
      short: '视频被曝光之后，有多少人顺着视频真的进了直播间。',
      judgement: '越高说明视频的「进房理由」越硬；低往往是因为结尾没有明确指令、或者理由不够。',
      analogy: '传单发了多少张、实际进店多少人的比例。',
      pro: 'I3 = 引流观看 / 视频曝光（proxy）；D-B 主指标（权重 0.686）；覆盖 31 条。',
      readTemplate: '曝光进房效率子分 {score}：{position}。',
      related: ['dim_db', 'i2_penetration', 'cta_strength'], dims: ['D-B'], usage: ['metric', 'chart']
    },
    {
      id: 'i4_scale', term: '引流观看规模（I4）', aliases: ['I4', '引流观看人次', '观看规模'],
      level: 'basic', category: '效果指标',
      short: '这条视频总共带来多少直播观看人次（取对数，看量级）。',
      judgement: '看量级、不看绝对值；高规模常伴随低效率，要跟 D-B 一起看，别只看「人多人少」。',
      analogy: '这条渠道一个月带进来的总人数。',
      pro: 'I4 = log10(观看×份额)；D-C 主指标（权重 0.451）；覆盖 34 条；本身受场次大小影响。',
      readTemplate: '引流观看规模子分 {score}：{position}。',
      related: ['dim_dc', 'y_share'], dims: ['D-C'], usage: ['metric', 'chart']
    },
    {
      id: 'i5_retention', term: '承接质量（I5）', aliases: ['I5', '承接质量'],
      level: 'basic', category: '效果指标',
      short: '观众进房之后的表现：平均停留、转粉、互动（按批次内百分位）。',
      judgement: '高 = 直播间接得住；低不一定是视频的问题，也可能是货盘/主播/场次承接问题。',
      analogy: '客人进店后逛了多久、加没加微信。',
      pro: '仅 B/D 截图 24 条覆盖；缺失时 D-C 用内容代理并降低 coverage；按批内百分位避免批次混杂。',
      readTemplate: '承接质量子分 {score}：{position}。',
      related: ['dim_dc', 'i4_scale', 'i6_conversion'], dims: ['D-C'], usage: ['metric', 'chart']
    },
    {
      id: 'i6_conversion', term: '成交效率（I6）', aliases: ['I6', '成交效率', '转化率'],
      level: 'basic', category: '效果指标',
      short: '场次级的成交效率（转化率/RPM 类指标，按批次内百分位）。',
      judgement: '受直播时长、账号体量、货盘影响很大，只能当低权重成分，不能当内容 KPI。',
      analogy: '店里营业额高，可能是营业时间长，不全是导购的功劳。',
      pro: 'RPM=GMV/直播分钟；权重 0.242×0.2209≈5.3%；覆盖 54 条但有混杂，只作低权重成分。',
      readTemplate: '成交效率子分 {score}：{position}（低权重成分，别单独下结论）。',
      related: ['dim_dc', 'rpm', 'i5_retention'], dims: ['D-C'], usage: ['metric', 'chart']
    },
    {
      id: 'i7_exposure', term: '视频曝光量（I7）', aliases: ['I7', '曝光量', '视频曝光'],
      level: 'basic', category: '效果指标',
      short: '这条视频被平台推了多少次（取对数看量级）。',
      judgement: '曝光 ≠ 导流：它只用来解释「是不是根本没被推出去」；曝光<1000 的样本已按异常剔除。',
      analogy: '传单印了多少张，和有多少人真的按传单进店无关。',
      pro: 'I7 = log10(视频曝光)；D-D 唯一指标（权重 1.0）→ 维度权重仅 0.1096；6 条<1000 已剔除。',
      readTemplate: '视频曝光量子分 {score}：{position}（曝光不是导流，只作控制）。',
      related: ['dim_dd', 'i2_penetration'], dims: ['D-D'], usage: ['metric', 'chart']
    },
    {
      id: 'i8_sales_lift', term: '视频引导成交增量（I8）', aliases: ['I8', '成交增量', '引导成交'],
      level: 'basic', category: '效果指标',
      short: '挂了车的视频能带来多少「看完视频后多出来的成交」（D 批列表 ↗ 数据）。',
      judgement: '样本只有 12 条，属于弱证据；别拿它当因果证明，也别单独用它判断视频好坏。',
      analogy: '只统计了少数门店的「看了视频后多买的单量」。',
      pro: 'D-C 权重 0.065；drop 敏感性 τ=0.916，剔除不影响全局排序；方向验证不显著。',
      readTemplate: '视频引导成交增量子分 {score}（弱指标，仅参考）。',
      related: ['dim_dc', 'i6_conversion'], dims: ['D-C'], usage: ['metric', 'chart']
    },
    {
      id: 'i9_natural', term: '自然流量占比（I9）', aliases: ['I9', '自然流量占比', '自然流量'],
      level: 'basic', category: '效果指标',
      short: '进直播间的人里，不是花钱买来的比例（1 − 付费占比）。',
      judgement: '越高说明导流更「自然」；它是份额的「含金量」调节，不单独下结论。付费占比>40% 时，高分要打折扣。',
      analogy: '店里客人里，路过自己走进来的比例。',
      pro: '仅 E 批 12 条覆盖；D-A 权重 0.168；付费占比与视频占比样本内 r≈+0.77，是最大混杂来源。',
      readTemplate: '自然流量占比子分 {score}：{position}（用于调节份额含金量）。',
      related: ['dim_da', 'y_share', 'paid_ratio'], dims: ['D-A'], usage: ['metric', 'chart']
    },
    {
      id: 'rpm', term: 'RPM（分钟产出）', aliases: ['RPM', '分钟产出', 'GPM'],
      level: 'advanced', category: '效果指标',
      short: '考古加口径的「每分钟成交额」，衡量整场直播的产出效率。',
      judgement: '不是导流指标：受直播时长、账号体量、货盘影响，禁止当 Y 或内容 KPI；在本模型里只是 I6 的低权重成分。',
      analogy: '用「每分钟营业额」评价一家店，会被营业时长和客单价带偏。',
      pro: 'RPM = GMV / 直播分钟数；GPM=GMV/观看人次×1000，混杂承接与货盘；二者均不作目标变量。',
      related: ['i6_conversion', 'paid_ratio'], dims: ['D-C'], usage: ['advanced']
    },
    {
      id: 'paid_ratio', term: '付费占比（千川/随心推）', aliases: ['付费占比', '投放占比', 'feed 占比'],
      level: 'basic', category: '数据质量',
      short: '直播间流量里，投放买来的占多少；用来判断「视频占比高是不是买来的」。',
      judgement: '>40% 时结论要打折扣并声明；它不进 DEI 分数，只做混杂披露与敏感性分析。',
      analogy: '店里客人里，多少是发券拉来的。',
      pro: '与 I9 互补（付费占比=1−自然占比）；样本内与视频引流占比 r≈+0.77；未观测投放会高估内容贡献。',
      readTemplate: '本场付费占比 {value}：{verdict}。',
      related: ['i9_natural', 'y_share', 'confidence'], dims: [], usage: ['metric', 'l1']
    },
    {
      id: 'weight', term: '权重', aliases: ['权重', 'weight'],
      level: 'basic', category: '方法',
      short: '每个指标/维度在总分里占多大分量。',
      judgement: '权重不是拍脑袋：业务先验 + 数据客观赋权 + 小样本收缩；看敏感性——权重小幅变动后排序稳不稳。',
      analogy: '期末总评里各科占比：主科占比高。',
      pro: '三层权重：指标层（AHP + 熵权-CRITIC）、维度层（先验 + 经验贝叶斯）、类别层（K1–K6 × 意图偏移）；全部配置化、可审计。',
      related: ['class_weight', 'ahp', 'entropy_critic', 'sensitivity'], dims: [], usage: ['advanced']
    },
    {
      id: 'class_weight', term: '类别条件化权重', aliases: ['类别条件化', '类内权重', 'class_weight'],
      level: 'basic', category: '方法',
      short: '同样的四个维度，不同内容类别/导流意图的权重不一样。',
      judgement: '用于解释与建议排序；类内 vs 全局排序差异不显著（τ≈0.92），别拿它做个体级强结论。K3–K6 只是先验、未校准。',
      analogy: '文科生和理科生的评分权重不同，但总分仍可放在一起比。',
      pro: 'W_{d|k,intent} = normalize(W_d + γ_k·(class_prior_d − W_d) + intent_adj)，|Δ|≤0.15；K1/K2 做过数据方向校验，K3–K6 为 prior_only_uncalibrated。',
      related: ['weight', 'archetype', 'intent'], dims: [], usage: ['advanced', 'chart']
    },
    {
      id: 'ahp', term: 'AHP（层次分析法）', aliases: ['AHP', '层次分析法'],
      level: 'advanced', category: '方法',
      short: '请业务专家两两比较「哪个指标更重要」，再换算成权重的方法。',
      judgement: '看一致性 CR<0.10 才可信；它是业务先验，不是从数据里拟合出来的结论。',
      analogy: '让几个老师分别排序「哪门课更重要」，再取共识。',
      pro: '维度先验 0.40 / 0.25 / 0.25 / 0.10；所有判断矩阵 CR<0.01；解决「权重拍脑袋」的问题。',
      related: ['weight', 'entropy_critic', 'empirical_bayes'], dims: [], usage: ['advanced']
    },
    {
      id: 'entropy_critic', term: '熵权-CRITIC（客观赋权）', aliases: ['熵权', 'CRITIC', '客观赋权', '熵权-CRITIC'],
      level: 'advanced', category: '方法',
      short: '按数据本身的「区分度 + 相关性」客观算权重，减少人为主观。',
      judgement: '只有共同覆盖 ≥8 个样本才启用；小样本下只占小比例。纯客观赋权最不稳（E 三档仅 35.4%），所以要和 AHP 混合、不能单用。',
      analogy: '让数据自己投票；但小样本时投票结果容易偏，所以要听专家先验。',
      pro: '熵权看信息量、CRITIC 看对比强度与冲突性；混合系数 α=clip((n_common−8)/24, 0.10, 0.50)，final=(1−α)·AHP+α·objective。',
      related: ['weight', 'ahp', 'sensitivity'], dims: [], usage: ['advanced']
    },
    {
      id: 'empirical_bayes', term: '经验贝叶斯收缩（EB）', aliases: ['经验贝叶斯', 'EB', '收缩'],
      level: 'advanced', category: '方法',
      short: '样本少时把「数据算出来的权重」往业务先验拉一拉，避免拟合出漂亮但会漂移的权重。',
      judgement: 'n 小 → 先验主导（λ 大）；n 大 → 数据说话。本模型 λ≈0.32 属强收缩，是刻意的保守设计，不是「没校准」。',
      analogy: '年轻医生看病会参考主任经验，不会只信自己见过的几个病例。',
      pro: 'W = λ·prior + (1−λ)·evidence，λ 由证据有效样本量决定（n_eff=24→λ≈0.32）；配簇 bootstrap 95%CI。',
      related: ['weight', 'ahp', 'class_weight'], dims: [], usage: ['advanced']
    },
    {
      id: 'pls', term: 'PLS / Q²（预测检验）', aliases: ['PLS', 'NIPALS', 'Q²', 'Q2', '预测检验'],
      level: 'advanced', category: '方法',
      short: '检验「只用内容特征能不能预测效果」的交叉验证指标；Q²≤0 表示预测力还不如直接猜平均值。',
      judgement: 'Q²≤0 就是「不可稳定预测」——别把内容评分当效果预测，也别用内容分给投放预算排序。',
      analogy: '闭卷模拟考考砸了（Q²<0），说明这套复习法不能预测最终成绩。',
      pro: 'advanced NIPALS-PLS：内容→多因子 DEI 的 Q²=−0.120；内容→份额 OOF ρ≈0.494（p=0.052，n=17，与 v1 同水平）。',
      related: ['content_proxy', 'dei_content', 'v1_score'], dims: [], usage: ['advanced']
    },
    {
      id: 'geometric_dei', term: '几何 DEI（乘法漏斗）', aliases: ['几何 DEI', '乘法漏斗'],
      level: 'advanced', category: '方法',
      short: '用乘法而不是加法合成四个维度，避免「一项特别高掩盖另一项特别低」。',
      judgement: '与算术 DEI 排序基本一致（Kendall τ≈0.848），只作稳健性对照展示，不用于分档。',
      analogy: '木桶原理：最短的板决定能装多少水。',
      pro: '处理「份额×效率」负相关带来的补偿悖论；报告并列展示 arithmetic / geometric 两个值。',
      related: ['dei', 'sensitivity'], dims: [], usage: ['advanced']
    },
    {
      id: 'content_proxy', term: '内容代理（proxy）', aliases: ['内容代理', 'proxy', '代理分'],
      level: 'basic', category: '数据质量',
      short: '缺实测数据时，用内容因子（钩子/证明/机制/画面/结构）估算出来的维度分。',
      judgement: '代理分只解释「内容潜力」，置信度要打折；不能当实测效果，也不建议拿来跨视频排名。',
      analogy: '用「简历」推断工作能力：方向有参考，但不如试用期实测。',
      pro: 'F1–F5 → 维度；全代理时标 DEI_PROXY_ONLY、置信度×0.65；实测/代理 7:3 融合时标 blend。',
      related: ['dei_content', 'blend', 'coverage'], dims: [], usage: ['metric', 'advanced']
    },
    {
      id: 'blend', term: '实测+代理融合（blend）', aliases: ['blend', '实测代理融合', '融合分'],
      level: 'basic', category: '数据质量',
      short: '一个维度既有实测、又用内容代理补缺时，按比例混合出来的分。',
      judgement: '可信度排序：measured（实测）> blend（融合）> proxy（纯代理）。看维度来源标签决定要不要下强结论。',
      analogy: '一半看体检报告、一半看问卷自评。',
      pro: '实测:代理 = 7:3 融合；报告中 source 字段必须标 measured/proxy/blend，不能混写。',
      related: ['content_proxy', 'dimension_score', 'coverage'], dims: [], usage: ['metric', 'advanced']
    },
    {
      id: 'missing_indicator', term: '缺失指标', aliases: ['缺失指标', 'missing', '数据缺失'],
      level: 'basic', category: '数据质量',
      short: '某一项数据没采到（比如没截到承接质量、没拿到自然流量占比）。',
      judgement: '缺失 ≠ 0 分：维度内会按可用权重重新归一化，但覆盖率不足时会标「低置信/无效」。关键字段缺太多，类别都可能判不出来。',
      analogy: '考试缺考一门：不能按 0 分算总分，但也不能说成绩完整。',
      pro: 'status=missing 不得按 0 处理；关键字段缺失≥3 个→UNKNOWN；本数据集 I5 缺 30 条、I9 缺 42 条、I8 缺 42 条。',
      readTemplate: '缺失指标：{list}（{impact}）。',
      related: ['coverage', 'dei_valid', 'confidence'], dims: [], usage: ['metric', 'l1']
    },
    {
      id: 'l1', term: 'L1 高置信样本', aliases: ['L1', '高置信样本', 'L1 n=17'],
      level: 'advanced', category: '数据质量',
      short: '数据最可信的 17 条样本（E 批 12 条 + D 批 4 条 + B 批 1 条），主拟合只用它们。',
      judgement: '看到「L1 n=17」说明结论来自这批高置信数据；L2 弱标签只做一致性参考，不能当验证。',
      analogy: '只拿「有完整发票」的订单做财务分析。',
      pro: 'E 批 12（金标）+ D 31–34 + B15；Y 口径逐条核对截图；L2 弱标签 22 条仅一致性检验。',
      related: ['gold_standard', 'y_share', 'dei'], dims: [], usage: ['advanced']
    },
    {
      id: 'gold_standard', term: '金标', aliases: ['金标', 'gold', '人工标准答案'],
      level: 'advanced', category: '数据质量',
      short: '人工核对过、口径可靠的「标准答案」（E 批 12 条视频引流占比 + 人工高/中/低分组）。',
      judgement: '模型与金标一致 ≠ 能预测成交；DEI 与金标的一致性主要来自份额成分（去掉份额维度后 pairwise 仅 37.5%）。',
      analogy: '老师手工批改的样卷，用来校准自动阅卷系统。',
      pro: 'E 批三档：高 42.3–50.5% / 中 20.8–37.0% / 低 13.7–18.9%；DEI 三档 pairwise 85.4%（含份额成分），高 vs 中仅 56.25%。',
      related: ['l1', 'dei', 'y_share'], dims: [], usage: ['advanced']
    },
    {
      id: 'frozen', term: '冻结（frozen）', aliases: ['冻结', 'frozen', '定版'],
      level: 'advanced', category: '数据质量',
      short: '权重、阈值、口径定版，不再随手改，保证任何人事后都能复算出同一结果。',
      judgement: '引用数字先看版本号（如 2.0.0-frozen）；冻结 ≠ 完美，只代表「可审计、可复现」，仍要读它的失效条件。',
      analogy: '合同定稿盖章：之后改动必须走变更流程。',
      pro: 'model_spec_v2 = 2.0.0-frozen；改动需重新冻结、升版本、重跑 tests/evals，回归只升不降。',
      related: ['calibration_status', 'dei'], dims: [], usage: ['advanced']
    },
    {
      id: 'archetype', term: '内容形态（K1–K6）', aliases: ['内容形态', 'K1-K6', 'archetype'],
      level: 'basic', category: '分类',
      short: '按「这条视频主要靠什么方式做内容」分成 6 类：利益机制 / 效果证明 / 教程演示 / 剧情情绪 / 真人种草 / 无口播纯画面。',
      judgement: '类别影响权重与建议重点；双标签时以主类为主（0.6–0.7），副类只作参考。分类是规则法、不是人工金标。',
      analogy: '同样是卖粉底，有人靠「买一送六」，有人靠「半边脸实测」，打法不同、评法也不同。',
      pro: 'K1 18 / K2 21 / K4 6 / K3 4 / K5 3 / K6 2；判定用 Gate 准入闸 + 优先级 K6>K3>K1>K5>K4>K2 + 双标签。',
      related: ['k1', 'k2', 'k3', 'k4', 'k5', 'k6', 'class_weight'], dims: [], usage: ['class', 'badge']
    },
    {
      id: 'stage_s1', term: 'S1 钩子（前 3 秒）', aliases: ['S1', '钩子阶段', '前3秒'],
      level: 'basic', category: '四阶段',
      short: '视频开头 0–3 秒抓人的那一段：用痛点、悬念、利益把人留住。',
      judgement: '健康占比 5%–15%；要有具体人群/具体问题/具体利益，只喊「绝绝子」不算。钩子主要影响曝光，不直接决定导流效率。',
      analogy: '店门口的第一句话——决定人要不要进门。',
      pro: '钩子强度 0–3；7 类钩子（悬念反转/真人背书/剧情场景/优惠前置/痛点直击/效果展示/弱关联）；钩子 >35% 扣分。',
      related: ['hook_strength', 'stage_s2', 'stage_completeness'], dims: [], usage: ['advice', 'stage']
    },
    {
      id: 'stage_s2', term: 'S2 产品介绍（价值证明）', aliases: ['S2', '产品介绍阶段', '价值证明'],
      level: 'basic', category: '四阶段',
      short: '中间讲产品、给证据的那一段：演示/实测/对比/成分/参数，让人相信「真的有用」。',
      judgement: '健康占比 35%–70%；导流效率最高的组合是「演示 + 具体参数 + 对比」；<20% 说明产品没讲透。',
      analogy: '把菜端上来让人试吃——不是念菜单。',
      pro: '证明力 0–3；三类叠加（实测+对比+具体数据）=3；声画同步要求口播卖点 0.5s 内给画面证据（v_text_consistency）。',
      related: ['proof_strength', 'stage_s1', 'stage_s3'], dims: [], usage: ['advice', 'stage']
    },
    {
      id: 'stage_s3', term: 'S3 CTA 机制（行动理由）', aliases: ['S3', '机制阶段', 'CTA阶段'],
      level: 'basic', category: '四阶段',
      short: '给观众「为什么现在买」的理由：赠品套装、价格锚点、限时稀缺、试用保障。',
      judgement: '2 类以上机制+明确紧迫感最好；只有福利没有产品证据会吸来低质人群。机制要与直播间实际一致，否则违规。',
      analogy: '告诉客人「今天下单多送一份，只到今晚」。',
      pro: '机制强度 0–3；健康占比与 S4 合计 20%–45%；机制与直播不一致属合规风险。',
      related: ['mechanism_strength', 'stage_s2', 'stage_s4'], dims: [], usage: ['advice', 'stage']
    },
    {
      id: 'stage_s4', term: 'S4 进房引导（行动指令）', aliases: ['S4', '引导话术', '进房指令'],
      level: 'basic', category: '四阶段',
      short: '结尾告诉观众「现在去哪、为什么现在去」：进直播间 + 时间 + 专属福利。',
      judgement: '三件套缺一不可；缺 S4 几乎必然封顶 B（导流链路断裂）。CTA 别只塞在最后 1 秒，开场 10 秒可埋一次轻引导。',
      analogy: '试吃完了要告诉客人「收银台在左边，现在结账送赠品」。',
      pro: '引导强度 0–3；意图 A/B1/B2/C 判定核心；标准话术：机制一句→进房指令一句→时间/专属一句；健康占比与 S3 合计 20%–45%。',
      related: ['cta_strength', 'intent', 'stage_s3'], dims: [], usage: ['advice', 'stage']
    },
    {
      id: 'priority_p0', term: 'P0 立改', aliases: ['P0', '立改'],
      level: 'basic', category: '建议优先级',
      short: '最该先改的：通常直接关系导流链路是否成立（如缺进房指令、证明为 0）。',
      judgement: 'P0 不改，其他优化收益会被结构性问题吃掉；先改 P0，再谈 P1/P2。',
      analogy: '漏水先关阀门，再考虑换更漂亮的水龙头。',
      pro: 'P0 触发：维度明显短板（<45 或类别关键短板）、意图 C、证明缺失、导流链路断裂；通常 2–4 条。',
      related: ['priority_p1', 'tier_c', 'tier_d'], dims: [], usage: ['advice']
    },
    {
      id: 'priority_p1', term: 'P1 提升', aliases: ['P1', '提升项'],
      level: 'basic', category: '建议优先级',
      short: '重要但不紧急：补上能明显加分的项，如补演示/对比/具体数字、补机制第二类理由。',
      judgement: 'P0 做完后再做 P1；通常 3–5 条，按「改动成本低 × 影响大」排序。',
      analogy: '先把及格线保住，再冲高分题。',
      pro: 'P1 触发：中等维度短板（45–60）、单项证据缺失、CTA 强度不足 3；预计增益 5–10 分区间。',
      related: ['priority_p0', 'priority_p2'], dims: [], usage: ['advice']
    },
    {
      id: 'priority_p2', term: 'P2 加分', aliases: ['P2', '加分项'],
      level: 'basic', category: '建议优先级',
      short: '锦上添花：画面/节奏/口语化/贴片等体验优化，做了更好、不做也不影响链路。',
      judgement: 'S/A 档视频更关注 P2；C/D 档先别做 P2，容易白忙。',
      analogy: '房子不漏雨了，再考虑软装。',
      pro: 'P2 触发：高分区间的边际优化、画面质量/字幕/贴片/口语化；预计增益 2–5 分区间，置信度低。',
      related: ['priority_p1', 'tier_s', 'tier_a'], dims: [], usage: ['advice']
    },
    {
      id: 'factor_hook', term: '钩子力（F1）', aliases: ['F1', 'F1_hook', '钩子力'],
      level: 'basic', category: '内容因子',
      short: '内容侧第一个因子：前 3 秒抓人的力度。',
      judgement: '≥80 算强；低就补「具体人群 + 具体问题/利益」。注意钩子只影响曝光，别为它牺牲证明和 CTA。',
      analogy: '店门口第一句话的吸引力。',
      pro: 'F1 = 钩子强度归一（权重 0.6）+ 其他钩子特征；v1 主权重 0.8、v2 类内权重约 0.28。',
      related: ['hook_strength', 'stage_s1'], dims: [], usage: ['chart', 'factor']
    },
    {
      id: 'factor_proof', term: '证明力（F2）', aliases: ['F2', 'F2_proof', '证明力因子'],
      level: 'basic', category: '内容因子',
      short: '内容侧第二个因子：用演示/实测/对比/成分/数字让人相信「真的有用」。',
      judgement: '≥70 算稳；只有形容词、没有证据就会低。提升路径：加一次可验证的演示时刻。',
      analogy: '说「好吃」不如让人试吃一口。',
      pro: 'F2 = 证明强度 0.5 + 有演示 0.2 + 有对比 0.15 + 有具体数字 0.15；是导流效率 D-B 的关键内容杠杆。',
      related: ['proof_strength', 'stage_s2'], dims: [], usage: ['chart', 'factor']
    },
    {
      id: 'factor_mechanism', term: '机制力（F3）', aliases: ['F3', 'F3_mechanism', '机制力因子'],
      level: 'basic', category: '内容因子',
      short: '内容侧第三个因子：给「现在买」的理由——赠品、价格锚点、限时。',
      judgement: '≥80 算强；但机制强、证明弱时反而危险（吸薅羊毛人群），要和 F2 一起看。',
      analogy: '促销喇叭喊得响，但得先让人相信东西好。',
      pro: 'F3 = 机制强度 0.5 + 赠品 0.2 + 价格锚点 0.2 + 紧迫 0.1；K1 类内权重最高。',
      related: ['mechanism_strength', 'stage_s3', 'benefit_led'], dims: [], usage: ['chart', 'factor']
    },
    {
      id: 'factor_visual', term: '画面力（F4）', aliases: ['F4', 'F4_visual', '画面力因子'],
      level: 'basic', category: '内容因子',
      short: '内容侧第四个因子：画面质量、产品可见度、真人出镜、字幕。',
      judgement: '≥75 算好；画面是「信任门槛」，粗糙会拉低完播，但它不是导流核心。',
      analogy: '店面装修：不决定菜好不好吃，但影响敢不敢进。',
      pro: 'F4 = 画面质量 0.35 + 产品可见度 0.3 + 真人出镜 0.2 + 字幕 0.15；v1 主权重 0.2。',
      related: ['visual_quality', 'product_visibility', 'face_presence'], dims: [], usage: ['chart', 'factor']
    },
    {
      id: 'factor_structure', term: '结构力（F5）', aliases: ['F5', 'F5_structure', '结构力因子'],
      level: 'basic', category: '内容因子',
      short: '内容侧第五个因子：四阶段是否完整、卖点是否聚焦、声画是否同步。',
      judgement: '≥80 算好；结构缺段通常直接拖低导流链路，优先检查 S3/S4。',
      analogy: '文章有没有开头—论证—结尾。',
      pro: 'F5 = 阶段完整度 0.45 + 音画一致 0.3 + 卖点聚焦 0.25；四阶段完整度 4/4 为满分。',
      related: ['stage_completeness', 'v_text_consistency', 'info_focus'], dims: [], usage: ['chart', 'factor']
    },
    {
      id: 'k1', term: 'K1 利益机制型', aliases: ['K1', '利益机制型'],
      level: 'basic', category: '分类',
      short: '主要靠「福利/机制/价格」拉人：买赠、折扣、限时、专属价。',
      judgement: '机制强、证明弱是通病：容易吸来薅羊毛人群、进房后承接差。先补 5–8 秒产品证明，再报机制。',
      analogy: '门口喇叭喊「买一送六」，但没人试过产品，来的多是只图便宜的人。',
      pro: '占 18/54；G1 规则：福利主导 或 benefit_led 或（机制≥2 且 证明≤1）；类内权重份额最高（约 0.43–0.46）；重点 S2 证明 + S4 进房指令。',
      related: ['archetype', 'factor_mechanism', 'benefit_led'], dims: ['D-A', 'D-C'], usage: ['class', 'advice']
    },
    {
      id: 'k2', term: 'K2 效果证明型', aliases: ['K2', '效果证明型'],
      level: 'basic', category: '分类',
      short: '主要靠「效果/实测/对比」证明产品有用。',
      judgement: '证明强、机制/进房弱是通病：用户看完觉得好，却没有立刻行动的理由。补购买理由 + 进房指令。',
      analogy: '试吃很好吃，但没人告诉你去哪买、今天买有什么好处。',
      pro: '占 21/54；G2 兜底类：证明≥2 且非其他闸门；常见 K1/K2 双标签；重点 S3 机制 + S4 进房。',
      related: ['archetype', 'factor_proof'], dims: ['D-B'], usage: ['class', 'advice']
    },
    {
      id: 'k3', term: 'K3 教程演示型', aliases: ['K3', '教程演示型'],
      level: 'basic', category: '分类',
      short: '主要靠「教你一步步怎么做」的内容形态。',
      judgement: '教程容易收藏、导流意图弱：把结论前置，把完整版/选色答疑搬进直播间，给进房理由。',
      analogy: '免费的菜谱看的人多，但想让人来店里学，得给个「到店才有」的理由。',
      pro: '占 4/54，prior_only_uncalibrated；A+B 意图仅 1/4；重点 S1 结论前置 + S4 直播承接。',
      related: ['archetype', 'stage_s1', 'stage_s4'], dims: [], usage: ['class', 'advice']
    },
    {
      id: 'k4', term: 'K4 剧情/情绪型（叙事型）', aliases: ['K4', '剧情情绪型', '剧情型'],
      level: 'basic', category: '分类',
      short: '主要靠剧情、悬念、情绪推进的内容形态。',
      judgement: '流量可能强、产品证据弱：剧情高潮后 3 秒内要切到产品证据与行动，否则看完不知道卖什么。',
      analogy: '微电影很感人，但结尾如果不出现产品和购买方式，观众只能记住剧情。',
      pro: '占 6/54，prior_only；v2 判定由叙事线索（钩子+场景+文本量/时长）驱动；常见 K4/K2、K4/K1 双标签。',
      related: ['archetype', 'factor_proof'], dims: ['D-B', 'D-C'], usage: ['class', 'advice']
    },
    {
      id: 'k5', term: 'K5 真人种草型', aliases: ['K5', '真人种草型'],
      level: 'basic', category: '分类',
      short: '主要靠「真人自用/身边人背书」建立信任的内容形态。',
      judgement: '信任强、可验证证据常不足：补具体色号/持妆时长/前后对比，别只讲「我用着好」。',
      analogy: '朋友说「这家店好吃」你会去试；但他要是说「这道菜我吃了半年、你点这个」，你更信。',
      pro: '占 3/54（全部在 E 批，类目与批次混淆），prior_only；禁止跨批推断；类内权重给先验展示。',
      related: ['archetype', 'proof_strength'], dims: ['D-B', 'D-C'], usage: ['class', 'advice']
    },
    {
      id: 'k6', term: 'K6 无口播纯画面型', aliases: ['K6', '无口播纯画面型', '纯画面型'],
      level: 'basic', category: '分类',
      short: '没有口播（或极少字），主要靠画面+音乐+字幕表达。',
      judgement: '信息密度低：必须用 3 屏字幕把「人群+效果/参数+进房指令」说清，否则用户不知道去哪。',
      analogy: '默片时代要靠字幕卡讲故事：没有字，观众只能看热闹。',
      pro: '占 2/54；意图常为 UNKNOWN；无 I1 覆盖、不参与校准；只在展示与建议中使用，标样本不足。',
      related: ['archetype', 'subtitle', 'cta_strength'], dims: [], usage: ['class', 'advice']
    },
    {
      id: 'intent', term: '导流意图（A/B1/B2/C）', aliases: ['导流意图', '意图', 'intent'],
      level: 'basic', category: '分类',
      short: '视频结尾想让观众「去哪」：进直播间（A）、挂车（B1）、搜索/橱窗（B2），还是纯种草（C）。',
      judgement: '导流链路看 S4：A 最直接，C 等于没有导流；B1/B2 要补进房理由。意图判错时建议会跑偏，低置信要人工复核。',
      analogy: '导购最后一句是「进来看看」「点购物车」还是「搜我」，效果路径完全不同。',
      pro: 'A 强进房 / B1 弱进房-挂车 / B2 弱进房-搜索橱窗 / C 无导流意图；B1+B2 家族=B；判定优先级 A>B1>B2>C，A 一票决定。',
      related: ['intent_a', 'intent_b1', 'intent_b2', 'intent_c', 'stage_s4'], dims: [], usage: ['class', 'badge']
    },
    {
      id: 'intent_a', term: 'A 强进房', aliases: ['A 意图', '强进房'],
      level: 'basic', category: '分类',
      short: '明确让观众进直播间（最好带时间/专属福利）。',
      judgement: '意图已完整：保持，并检查声画一致、指令别只出现在最后 1 秒（开场 10 秒可埋一次轻引导）。',
      analogy: '客人已经知道在哪结账了，只需要确认收银台没被挡住。',
      pro: 'cta_live_instruction=1 即判 A；B1 与 A 的区别是有没有「进房」动作；A 类样本 22/54。',
      related: ['intent', 'cta_strength', 'stage_s4'], dims: [], usage: ['class', 'badge']
    },
    {
      id: 'intent_b1', term: 'B1 弱进房-挂车', aliases: ['B1', '弱进房-挂车', '挂车'],
      level: 'basic', category: '分类',
      short: '不要求进直播间，引导点小黄车/商品卡直接买。',
      judgement: '看着有行动，其实没把流量导进直播间：加一句进房指令 + 专属福利，通常比只挂车更符合直播场景。',
      analogy: '把人引导到网店下单，却没让人进直播间看实时讲解和专属价。',
      pro: 'cta_destination=cart，或价格贴片/赠品/价格锚点代理；legacy 代理命中≥2 个才给 ok；建议补 A 类进房动作。',
      related: ['intent', 'stage_s4', 'price_anchor'], dims: [], usage: ['class', 'badge']
    },
    {
      id: 'intent_b2', term: 'B2 弱进房-搜索橱窗', aliases: ['B2', '搜索橱窗'],
      level: 'basic', category: '分类',
      short: '引导去搜索/主页/橱窗，而不是进直播间。',
      judgement: '行动路径更长、流失更多：优先把「搜索/橱窗」改成「直播间见」，并给一个现在进房的理由。',
      analogy: '让客人自己搜店名找过来，不如直接带他到门口。',
      pro: 'cta_destination∈{search,profile}；legacy 代理：有弱 CTA 且无挂车信号；B2 建议方向与 B1 类似但更强调路径缩短。',
      related: ['intent', 'stage_s4'], dims: [], usage: ['class', 'badge']
    },
    {
      id: 'intent_c', term: 'C 无导流意图', aliases: ['C 意图', '无导流意图'],
      level: 'basic', category: '分类',
      short: '纯种草，没有任何「去哪」的行动指令。',
      judgement: '导流链路断裂：结尾 3–5 秒必须补「进直播间 + 时间 + 专属福利」，这是最直接、最值得先改的一处。',
      analogy: '广告拍得很好，最后却没说在哪买、什么时候买。',
      pro: 'cta_strength=0 且无进房/视觉 CTA；无文案样本可能是 UNKNOWN（不是 C）；C 类 13/54。',
      related: ['intent', 'stage_s4', 'priority_p0'], dims: [], usage: ['class', 'badge']
    },
    {
      id: 'dual_label', term: '双标签（mixed）', aliases: ['双标签', 'mixed', '混合类'],
      level: 'basic', category: '分类',
      short: '一条视频同时像两类（比如既讲机制又做证明），所以给「主类 + 副类」两个标签。',
      judgement: '主类决定权重与建议方向，副类只影响置信度；双标签会打折类别置信度，报告里要标明副类。',
      analogy: '一首歌既是流行又是电子：主风格决定分类，但编曲里确实有另一种元素。',
      pro: 'K1/K2 双强 21 条（38.9%）；primary/secondary = 0.6/0.4（K4 系 0.7/0.3）；类别置信度×0.75，建议人工复核内容形态。',
      related: ['archetype', 'confidence', 'class_weight'], dims: [], usage: ['class', 'badge']
    },
    {
      id: 'live_slice', term: '直播切片', aliases: ['切片', '直播现场', 'is_live_slice'],
      level: 'basic', category: '分类',
      short: '画面来自直播现场录屏/切片（有直播间 UI、倒计时、在线人数、购物车等视觉线索）。',
      judgement: '只打标记、不单独分类：切片通常承接强，但要单独看它的内容结构是否完整。',
      analogy: '演唱会现场录像：气氛很足，但作为宣传片还得看有没有讲清楚卖点。',
      pro: 'v2 flag：约 6 条（22/30/31/43/44/45）；样本≥10 且与 K1–K6 有稳定区分后再考虑升级为独立类。',
      related: ['intent', 'archetype'], dims: [], usage: ['class', 'advanced']
    },
    {
      id: 'content_factor', term: '内容因子（F1–F5）', aliases: ['内容因子', 'F1-F5', 'content_factors'],
      level: 'basic', category: '内容因子',
      short: '把内容侧拆成五块各算一个 0–100 分：钩子、证明、机制、画面、结构。',
      judgement: '因子分只弱预测份额/效率，不能稳定预测综合 DEI（PLS Q²≤0）；用来看「哪段内容弱」，不要拿它当效果预测。',
      analogy: '体检单项指标：能提示哪项要注意，但不能替代最终诊断。',
      pro: 'F1 钩子 / F2 证明 / F3 机制 / F4 画面 / F5 结构；权重因类别不同；内容→DEI 不可稳定预测，无实测时只作代理。',
      related: ['factor_hook', 'factor_proof', 'factor_mechanism', 'factor_visual', 'factor_structure'], dims: [], usage: ['chart', 'advanced']
    },
    {
      id: 'hook_strength', term: '钩子强度', aliases: ['hook_strength', '钩子分'],
      level: 'basic', category: '内容特征',
      short: '前 3 秒抓人的力度：0 无 / 1 平铺直叙 / 2 明确痛点或利益 / 3 强冲突、强反差、强利益前置。',
      judgement: '2 分以上够用；钩子主要影响曝光，不直接决定导流效率——别为了钩子牺牲后面的证明和 CTA。',
      analogy: '店门口第一句话，决定人要不要停下来听。',
      pro: '0–3 序数；钩子占比健康线 5%–15%（>35% 扣分）；B 组 7 类钩子类型主要影响曝光分布。',
      readTemplate: '钩子强度 {value}/3：{verdict}。',
      related: ['factor_hook', 'stage_s1', 'duration'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'proof_strength', term: '证明力', aliases: ['proof_strength', '证明强度'],
      level: 'basic', category: '内容特征',
      short: '让人相信「真的有用」的证据强度：演示、实测、对比、成分、具体数字。',
      judgement: '≥2 才像样；「演示 + 对比 + 具体参数」三类叠加最有效；只有形容词不算证明。',
      analogy: '说「好吃」不如让人试吃一口。',
      pro: '0–3：0 无 / 1 单一弱证明 / 2 有演示或成分 / 3 实测+对比+数据或多重证明；证明是导流效率 D-B 的关键内容杠杆。',
      readTemplate: '证明力 {value}/3：{verdict}。',
      related: ['factor_proof', 'stage_s2', 'demo_proof'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'mechanism_strength', term: '机制力', aliases: ['mechanism_strength', '机制强度'],
      level: 'basic', category: '内容特征',
      short: '给观众「现在买」的理由：赠品/套装、价格锚点、限时稀缺、试用保障。',
      judgement: '2 类以上机制 + 明确紧迫感最好；只有福利没产品证据，会吸来薅羊毛人群，进房后承接差。机制必须与直播间实际一致。',
      analogy: '促销喇叭喊得响，但得先让人相信东西好。',
      pro: '0–3：无 / 单一 / 双机制 / 多机制+紧迫；与 proof_strength≤1 组合时触发 benefit_led_weak_product 风险标记。',
      readTemplate: '机制力 {value}/3：{verdict}。',
      related: ['factor_mechanism', 'stage_s3', 'benefit_led'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'cta_strength', term: '引导强度（CTA）', aliases: ['cta_strength', 'CTA', '引导强度', '进房引导'],
      level: 'basic', category: '内容特征',
      short: '让观众「去行动」的指令强度：没有 / 暗示 / 明确进房 / 进房+时间+专属福利。',
      judgement: '3 分 = 三件套（机制一句 + 进房指令一句 + 时间/福利一句）；<2 分通常导流链路偏弱。',
      analogy: '试吃完了要告诉客人「收银台在左边，现在结账送赠品」。',
      pro: '0–3；S3+S4 健康占比 20%–45%（<10% 扣分）；首个 CTA 越早越好，但要与钩子质量权衡。',
      readTemplate: '引导强度 {value}/3：{verdict}。',
      related: ['stage_s4', 'intent', 'factor_structure'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'v_text_consistency', term: '图文一致性（声画同步）', aliases: ['v_text_consistency', '图文一致性', '声画同步'],
      level: 'basic', category: '内容特征',
      short: '口播说的卖点，画面有没有同步给出证据（成分→特写、持妆→实测、福利→贴片）。',
      judgement: '≥2 算基本同步；0–1 会出现「说了但没看到」，观众不信。没有画面证据的卖点宁可删掉。',
      analogy: '服务员报菜名，后厨却上错了菜——说和做对不上。',
      pro: '0–3：画不对题 / 弱相关 / 基本同步 / 强同步；要求口播卖点 0.5 秒内出现对应画面证据。',
      readTemplate: '图文一致性 {value}/3：{verdict}。',
      related: ['factor_structure', 'visual_quality'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'visual_quality', term: '画面质量', aliases: ['visual_quality_score', '画质', '画面质感'],
      level: 'basic', category: '内容特征',
      short: '画面的打光、清晰度、构图、背景干不干净。',
      judgement: '1 粗糙 / 2 一般 / 3 精致；画面粗糙会拉低完播与信任，但它是「信任门槛」，不是导流核心。',
      analogy: '店面装修：不决定菜好不好吃，但影响敢不敢进。',
      pro: '自动指标健康范围：亮度 0.35–0.75、色彩丰富度 0.08–0.30、清晰度≥0.3、切换率 0.15–0.45 次/秒（1s 抽样）。',
      readTemplate: '画面质量 {value}/3：{verdict}。',
      related: ['factor_visual', 'product_visibility', 'face_presence'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'product_visibility', term: '产品可见度', aliases: ['product_visibility', '产品露出'],
      level: 'basic', category: '内容特征',
      short: '产品在画面里出现得清不清楚：有没有特写、包装能不能看清。',
      judgement: '0 无 / 1 出现但小 / 2 手持近景 / 3 特写+包装；关键证明时刻建议至少到 2，别让产品只当背景。',
      analogy: '介绍一道菜，至少得让人看清盘子里是什么。',
      pro: '0–3 序数；画面力 F4 权重 0.3；自动近景占比 closeup_ratio 可作代理。',
      readTemplate: '产品可见度 {value}/3：{verdict}。',
      related: ['factor_visual', 'visual_quality'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'face_presence', term: '真人出镜', aliases: ['face_presence', '出镜', '真人'],
      level: 'basic', category: '内容特征',
      short: '画面里有没有真人出镜（0 无 / 1 单一真人 / 2 多人物或剧情）。',
      judgement: '底妆类目建议至少 1；真人演示比纯产品图更容易建立信任，但不是必须——关键看有没有「证明时刻」。',
      analogy: '看房时有人带你走一圈，比只看户型图更容易下决心。',
      pro: '0–2 序数；画面力 F4 权重 0.2；与 face_frame_ratio 配合看真人占比。',
      readTemplate: '真人出镜 {value}/2：{verdict}。',
      related: ['factor_visual', 'face_presence'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'demo_proof', term: '演示/实测证据', aliases: ['demo_proof', 'has_demo_proof', '实测证据'],
      level: 'basic', category: '内容特征',
      short: '画面里有没有真的「演示给你看」：上脸过程、试色对比、持妆/防水测试、质地展示。',
      judgement: '有演示是证明力的地基；只讲成分和参数、没有画面演示，观众会半信半疑。底妆类目建议至少 1 个「证明时刻」。',
      analogy: '卖菜刀说「很锋利」不如当场切一刀。',
      pro: 'has_demo_proof（文本）/ demo_presence（画面）任一为 1；证明力 F2 中演示类证据权重最高；与 demo_type、proof_moment 配合看。',
      readTemplate: '演示/实测证据：{verdict}。',
      related: ['proof_strength', 'factor_proof', 'stage_s2'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'price_anchor', term: '价格锚点', aliases: ['price_anchor', 'has_price_anchor', '价格对比'],
      level: 'basic', category: '内容特征',
      short: '给出「平时多少、今天多少」的价格对比，让观众觉得占到便宜。',
      judgement: '有锚点比没锚点更有行动理由；但价格必须与直播间实际一致，否则是合规风险。',
      analogy: '商场标「原价 299，今日 199」。',
      pro: 'has_price_anchor（0/1）；机制力 F3 权重 0.2；与容量折算、赠品叠加时机制的「获得感」更强。',
      readTemplate: '价格锚点：{verdict}。',
      related: ['mechanism_strength', 'factor_mechanism', 'stage_s3'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'gift_bundle', term: '赠品/套装', aliases: ['has_gift_bundle', '赠品', '套装', '买赠'],
      level: 'basic', category: '内容特征',
      short: '买正装送小样/替换装/工具，或直接做成套装。',
      judgement: '写清件数和价值（拍一发六）比只说「送很多」有效；但赠品要真实可发，且不能让赠品挤掉产品证明。',
      analogy: '买手机送壳和膜——「到手就能用」的获得感。',
      pro: 'has_gift_bundle（0/1）；机制力 F3 权重 0.2；K1 利益机制型的核心机制之一，占比过高时触发 benefit_led 风险。',
      readTemplate: '赠品/套装：{verdict}。',
      related: ['mechanism_strength', 'factor_mechanism', 'benefit_led'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'urgency', term: '紧迫/稀缺', aliases: ['has_urgency', '紧迫感', '限时限量'],
      level: 'basic', category: '内容特征',
      short: '「只到今晚 24 点」「库存最后一批」这类让人现在行动的理由。',
      judgement: '要有真实依据，不能天天「最后一天」；紧迫感要和时间点、库存事实对应，否则观众免疫且可能违规。',
      analogy: '演唱会门票「最后 100 张」——不买就没了。',
      pro: 'has_urgency（0/1）；机制强度 3 的组成之一（多机制+强紧迫）；与 cta_urgency 一起看引导强度。',
      readTemplate: '紧迫/稀缺信息：{verdict}。',
      related: ['mechanism_strength', 'cta_strength'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'trial_guarantee', term: '试用/退货保障', aliases: ['has_trial_guarantee', '试用保障', '退货保障'],
      level: 'basic', category: '内容特征',
      short: '「先拿试用装试色，不满意可退」这类降低决策风险的承诺。',
      judgement: '能降低下单顾虑；写清规则（是否包邮、什么条件退）比空喊「放心买」可信。别承诺平台规则之外的无理由退货。',
      analogy: '先试吃再买整盒。',
      pro: 'has_trial_guarantee（0/1）；机制强度组成之一；与「试用装/先试色」话术配套，注意合规表述。',
      readTemplate: '试用/退货保障：{verdict}。',
      related: ['mechanism_strength', 'factor_mechanism'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'shade_fit', term: '色号/肤质适配', aliases: ['shade_or_fit', '色号适配', '肤质适配'],
      level: 'basic', category: '内容特征',
      short: '告诉观众「你这种肤色/肤质该选哪个色号或版本」。',
      judgement: '有适配信息能提高「看到的人正好是想买的人」的效率（D-B）；只给「谁适合」不够，最好也点一句「谁不适合」。',
      analogy: '药店导购问「你是干咳还是痰咳」再拿药。',
      pro: 'shade_or_fit（0/1）；导流效率 D-B 的内容抓手；底妆类目里「色号/肤质」是最强的精准适配信号之一。',
      readTemplate: '色号/肤质适配：{verdict}。',
      related: ['i3_entry', 'proof_strength', 'stage_s2'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'subtitle', term: '字幕', aliases: ['subtitle_presence', '有无字幕', '字幕密度'],
      level: 'basic', category: '内容特征',
      short: '画面有没有口播字幕、字幕密不密（0 无 / 1 少 / 2 中 / 3 满屏大字）。',
      judgement: '底妆类目没有字幕会丢一半信息；但满屏大字（3）会挡画面，关键帧配大字、其他保持 2 左右最好。',
      analogy: '看电视开不开字幕：不开也能看，但漏信息。',
      pro: 'subtitle_presence（0/1）+ subtitle_density（0–3）；K6 无口播类必须靠字幕承载信息；画面力 F4 权重 0.15。',
      readTemplate: '字幕情况：{verdict}。',
      related: ['k6', 'factor_visual', 'visual_quality'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'stage_completeness', term: '四阶段完整度', aliases: ['stage_completeness', '完整度'],
      level: 'basic', category: '内容特征',
      short: '一条合格导流视频该有的四段——钩子→产品介绍→机制→进房引导——齐了几段。',
      judgement: '4 段齐全是基础；缺 S4 几乎必然封顶 B（导流链路断裂），缺 S3 少购买理由。补齐优先补 S3/S4。',
      analogy: '一篇作文有没有开头、论证、结尾。',
      pro: '0–4；健康占比：S1 5%–15% / S2 35%–70% / S3+S4 20%–45%；单段吞掉全片要扣分。',
      readTemplate: '四阶段完整度 {value}/4：{verdict}。',
      related: ['stage_s1', 'stage_s2', 'stage_s3', 'stage_s4', 'factor_structure'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'info_focus', term: '卖点聚焦度', aliases: ['info_focus', '卖点聚焦'],
      level: 'basic', category: '内容特征',
      short: '一条视频是打透一个主卖点，还是堆了一堆卖点。',
      judgement: '2 最好（单点打透）；0 = 堆砌，观众记不住。其余卖点一句话带过。',
      analogy: '广告语只讲一件事才记得住。',
      pro: '0–2：堆砌多卖点 / 一般 / 单点打透；与结构力 F5 正相关，影响记忆与转化。',
      readTemplate: '卖点聚焦度 {value}/2：{verdict}。',
      related: ['factor_structure', 'stage_completeness'], dims: [], usage: ['feature', 'chart']
    },
    {
      id: 'benefit_led', term: '福利主导证据不足', aliases: ['benefit_led_weak_product', '福利主导'],
      level: 'basic', category: '内容特征',
      short: '福利讲得比产品证明还多，属于「先让利、后证明」的顺序反了。',
      judgement: '命中 = 风险信号：会吸来薅羊毛人群，进房后承接差。改法：先补 5–8 秒证明，再报机制。',
      analogy: '还没让人相信东西好，就先喊「买一送六」。',
      pro: 'proof_strength≤1 且 mechanism_strength≥2；K1 核心特征之一；advice 引擎 P0 触发器。',
      readTemplate: '福利主导证据不足：{verdict}。',
      related: ['mechanism_strength', 'proof_strength', 'k1'], dims: [], usage: ['feature', 'advice']
    },
    {
      id: 'duration', term: '时长健康线', aliases: ['时长', 'duration_s', '视频时长'],
      level: 'basic', category: '内容特征',
      short: '视频多长比较合适：效果好的样本大致 10–113 秒（中位约 59 秒）。',
      judgement: '<10 秒信息不够、>90 秒要每 10 秒有信息增量；不是越长越好。钩子>35% 或单段吞全片要扣分。',
      analogy: '一集剧：太短讲不清，太长没耐心。',
      pro: '本模型：好 10–113s / 一般 23–180s；超 90s 需持续信息增量；结构占比带见 stage_completeness。',
      readTemplate: '时长 {value}s：{verdict}。',
      related: ['stage_completeness', 'hook_strength'], dims: [], usage: ['feature', 'chart']
    }
  ];

  /* ======================================================================
     索引与工具函数
     ====================================================================== */
  var byId = Object.create(null);
  var byTerm = Object.create(null);
  var levelCount = { basic: 0, advanced: 0 };
  var categoryMap = Object.create(null);
  var dimMap = { 'D-A': [], 'D-B': [], 'D-C': [], 'D-D': [] };
  var allNames = [];

  terms.forEach(function (t) {
    t.aliases = t.aliases || [];
    t.related = t.related || [];
    t.dims = t.dims || [];
    t.usage = t.usage || [];
    t.level = t.level === 'advanced' ? 'advanced' : 'basic';
    t.readTemplate = t.readTemplate || '';
    if (byId[t.id]) { throw new Error('glossary: duplicate id ' + t.id); }
    byId[t.id] = t;
    levelCount[t.level] = (levelCount[t.level] || 0) + 1;
    categoryMap[t.category] = (categoryMap[t.category] || 0) + 1;
    var names = [t.term].concat(t.aliases);
    for (var i = 0; i < names.length; i++) {
      var n = String(names[i] || '').trim();
      if (!n) { continue; }
      if (!byTerm[n]) { byTerm[n] = t; }
      allNames.push({ name: n, id: t.id });
    }
    for (var d = 0; d < t.dims.length; d++) {
      if (dimMap[t.dims[d]]) { dimMap[t.dims[d]].push(t.id); }
    }
  });

  // 长词优先匹配，避免「DEI」抢先吃掉「DEI_global」之类
  allNames.sort(function (a, b) { return b.name.length - a.name.length; });

  /**
   * 模型术语 id 别名 → 词典规范 id。
   * 前端/data-gloss 里习惯用 D-A、DEI、I2、K1、A/B1/B2/C、S1…S4、P0…P2 等模型写法，
   * 这里统一映射，保证 GLOSSARY.get('D-A') 与 GLOSSARY.get('dim_da') 等价。
   */
  var ID_ALIAS = {
    'D-A': 'dim_da', 'D-B': 'dim_db', 'D-C': 'dim_dc', 'D-D': 'dim_dd',
    'dimension_da': 'dim_da', 'dimension_db': 'dim_db', 'dimension_dc': 'dim_dc', 'dimension_dd': 'dim_dd',
    'DEI': 'dei', 'dei': 'dei',
    'DEI_global': 'dei_global', 'DEI_content': 'dei_content', 'dei_content': 'dei_content',
    'DEI_measured': 'dei_measured', 'dei_measured': 'dei_measured',
    'DEI_valid': 'dei_valid', 'dei_valid': 'dei_valid',
    'COVERAGE': 'coverage', 'CoVeRaGe': 'coverage',
    'CONFIDENCE': 'confidence',
    'I1': 'y_share', 'I2': 'i2_penetration', 'I3': 'i3_entry', 'I4': 'i4_scale',
    'I5': 'i5_retention', 'I6': 'i6_conversion', 'I7': 'i7_exposure', 'I8': 'i8_sales_lift', 'I9': 'i9_natural',
    'K1': 'k1', 'K2': 'k2', 'K3': 'k3', 'K4': 'k4', 'K5': 'k5', 'K6': 'k6',
    'A': 'intent_a', 'B1': 'intent_b1', 'B2': 'intent_b2', 'C': 'intent_c', 'B': 'intent',
    'S1': 'stage_s1', 'S2': 'stage_s2', 'S3': 'stage_s3', 'S4': 'stage_s4',
    'P0': 'priority_p0', 'P1': 'priority_p1', 'P2': 'priority_p2',
    'F1': 'factor_hook', 'F1_hook': 'factor_hook',
    'F2': 'factor_proof', 'F2_proof': 'factor_proof',
    'F3': 'factor_mechanism', 'F3_mechanism': 'factor_mechanism',
    'F4': 'factor_visual', 'F4_visual': 'factor_visual',
    'F5': 'factor_structure', 'F5_structure': 'factor_structure',
    'tier_S': 'tier_s', 'tier_A': 'tier_a', 'tier_B': 'tier_b', 'tier_C': 'tier_c', 'tier_D': 'tier_d',
    'S': 'tier_s', 'T': 'tier_system',
    'hook': 'hook_strength', 'proof': 'proof_strength', 'mech': 'mechanism_strength',
    'cta': 'cta_strength', 'visual': 'visual_quality', 'structure': 'stage_completeness',
    'consistency': 'v_text_consistency'
  };

  function resolveId(id) {
    var key = String(id == null ? '' : id).trim();
    return ID_ALIAS[key] || key;
  }

  function get(id) {
    var key = String(id == null ? '' : id).trim();
    return byId[ID_ALIAS[key]] || byId[key] || null;
  }

  function getByTerm(name) {
    var key = String(name || '').trim();
    if (byTerm[key]) { return byTerm[key]; }
    // 去掉括号解释再试一次，如「DEI（导流效果指数）」→「DEI」
    var short = key.replace(/[（(].*?[）)]/g, '').trim();
    if (byTerm[short]) { return byTerm[short]; }
    for (var i = 0; i < allNames.length; i++) {
      if (allNames[i].name.toLowerCase() === key.toLowerCase()) { return byId[allNames[i].id]; }
    }
    return null;
  }

  function tip(id, opts) {
    var t = get(id);
    if (!t) { return null; }
    var o = opts || {};
    return {
      id: t.id, term: t.term, level: t.level, category: t.category,
      short: t.short, judgement: t.judgement, analogy: t.analogy,
      pro: t.level === 'advanced' || o.includePro ? t.pro : undefined,
      proHint: t.level === 'advanced' ? '进阶解释（点开查看）' : '为什么这样算/专业口径',
      readTemplate: t.readTemplate, related: t.related.slice(), dims: t.dims.slice(),
      tooltipText: t.short + '\n怎么判断：' + t.judgement + '\n打个比方：' + t.analogy
        + (t.level === 'advanced' ? '\n【进阶】' + t.pro : '')
    };
  }

  /** 可直接塞进 innerHTML 的术语标记（前端统一 .lf-term 样式 + 点击/悬停弹层） */
  function tooltipHTML(id, label) {
    var t = get(id);
    if (!t) { return escapeHtml(label == null ? id : label); }
    var text = label == null ? t.term : label;
    return '<span class="lf-term term lf-term--' + t.level + '" data-glossary="' + escapeHtml(t.id)
      + '" data-glossary-level="' + t.level + '" tabindex="0" role="button" aria-label="'
      + escapeHtml(t.term + '：' + t.short) + '">'
      + escapeHtml(text) + '</span>';
  }

  function list(filter) {
    var f = filter || {};
    return terms.filter(function (t) {
      if (f.level && t.level !== f.level) { return false; }
      if (f.category && t.category !== f.category) { return false; }
      if (f.dim && t.dims.indexOf(f.dim) < 0) { return false; }
      if (f.usage && t.usage.indexOf(f.usage) < 0) { return false; }
      if (f.q) {
        var q = String(f.q).toLowerCase();
        var hay = (t.term + ' ' + t.short + ' ' + t.pro + ' ' + t.aliases.join(' ')).toLowerCase();
        if (hay.indexOf(q) < 0) { return false; }
      }
      return true;
    });
  }

  function byDimension(dim) {
    var ids = dimMap[dim] || [];
    return ids.map(get).filter(Boolean);
  }

  function categories() {
    return Object.keys(categoryMap).map(function (name) {
      return { name: name, count: categoryMap[name] };
    });
  }

  /**
   * 在文本里找出所有术语（不重叠、长词优先）。
   * 返回 [{id, term, index, length}]
   */
  function find(text) {
    var src = String(text == null ? '' : text);
    var hits = [];
    var used = [];
    for (var i = 0; i < allNames.length; i++) {
      var item = allNames[i];
      var from = 0;
      while (from <= src.length - item.name.length) {
        var idx = src.indexOf(item.name, from);
        if (idx < 0) { break; }
        var end = idx + item.name.length;
        var overlap = false;
        for (var u = 0; u < used.length; u++) {
          if (idx < used[u][1] && end > used[u][0]) { overlap = true; break; }
        }
        if (!overlap) {
          used.push([idx, end]);
          hits.push({ id: item.id, term: item.name, index: idx, length: item.name.length });
        }
        from = end;
      }
    }
    hits.sort(function (a, b) { return a.index - b.index; });
    return hits;
  }

  /**
   * 把纯文本里出现的术语自动包上 tooltip（返回 HTML 字符串）。
   * 可选参数：{all: false(默认每词只包第一次), max: 12, skip: ['id']}
   * 用法：el.innerHTML = GLOSSARY.decorate(plainText)
   */
  function decorate(text, opts) {
    var o = opts || {};
    var max = o.max == null ? 12 : o.max;
    var src = String(text == null ? '' : text);
    var hits = find(src).filter(function (h) {
      return !o.skip || o.skip.indexOf(h.id) < 0;
    });
    if (!o.all) {
      var seen = {};
      hits = hits.filter(function (h) {
        if (seen[h.id]) { return false; }
        seen[h.id] = 1;
        return true;
      });
    }
    hits = hits.slice(0, max);
    var out = '';
    var cursor = 0;
    for (var i = 0; i < hits.length; i++) {
      var h = hits[i];
      out += escapeHtml(src.slice(cursor, h.index));
      out += tooltipHTML(h.id, h.term);
      cursor = h.index + h.length;
    }
    out += escapeHtml(src.slice(cursor));
    return out;
  }

  /**
   * 术语裸奔扫描（给前端/QA 用）：找出文本里出现但没被 tooltip 包裹的术语。
   * 返回 {ok, total, naked:[{id,term,count}], advancedNaked:[...], hint}
   */
  function auditText(text) {
    var src = String(text == null ? '' : text);
    var hits = find(src);
    var counter = Object.create(null);
    for (var i = 0; i < hits.length; i++) {
      var key = hits[i].id;
      counter[key] = (counter[key] || 0) + 1;
    }
    var naked = Object.keys(counter).map(function (id) {
      var t = get(id);
      return { id: id, term: t ? t.term : id, level: t ? t.level : 'basic', count: counter[id] };
    });
    // 已包裹的算「有解释」：调用方传入的是纯文本；若传 HTML 则先剥掉 lf-term 内的内容
    var advancedNaked = naked.filter(function (x) { return x.level === 'advanced'; });
    return {
      ok: naked.length === 0,
      total: naked.length,
      naked: naked,
      advancedNaked: advancedNaked,
      hint: naked.length === 0
        ? '未发现裸奔术语。'
        : '发现 ' + naked.length + ' 个术语没有 tooltip 解释；其中进阶术语 ' + advancedNaked.length
          + ' 个（商家层默认不应直接展示，请折叠或加 tooltip）。'
    };
  }

  /** 自检：给 node / QA 用 */
  function validate() {
    var errors = [];
    var warnings = [];
    var required = ['id', 'term', 'short', 'judgement', 'analogy', 'pro'];
    terms.forEach(function (t) {
      required.forEach(function (k) {
        if (!t[k] || !String(t[k]).trim()) { errors.push(t.id + ' 缺少字段 ' + k); }
      });
      if (['basic', 'advanced'].indexOf(t.level) < 0) { errors.push(t.id + ' level 非法：' + t.level); }
      if (!t.related.length) { warnings.push(t.id + ' 没有相关术语'); }
      t.related.forEach(function (r) {
        if (!byId[r]) { errors.push(t.id + ' related 指向不存在的术语：' + r); }
      });
      if (t.dims.some(function (d) { return ['D-A', 'D-B', 'D-C', 'D-D'].indexOf(d) < 0; })) {
        errors.push(t.id + ' dims 非法');
      }
    });
    if (terms.length < 45) { errors.push('术语数量不足 45：' + terms.length); }
    return {
      ok: errors.length === 0,
      errors: errors,
      warnings: warnings,
      stats: { count: terms.length, basic: levelCount.basic, advanced: levelCount.advanced, categories: categories() },
      version: VERSION
    };
  }

  var GLOSSARY = {
    version: VERSION,
    modelVersion: MODEL_VERSION,
    updatedAt: UPDATED_AT,
    count: terms.length,
    terms: terms,
    levels: { basic: '通俗', advanced: '进阶' },
    aliasMap: ID_ALIAS,
    resolveId: resolveId,
    get: get,
    getByTerm: getByTerm,
    tip: tip,
    tooltipHTML: tooltipHTML,
    list: list,
    byDimension: byDimension,
    categories: categories,
    find: find,
    decorate: decorate,
    auditText: auditText,
    validate: validate,
    stats: function () {
      return {
        count: terms.length,
        basic: levelCount.basic,
        advanced: levelCount.advanced,
        categories: categories(),
        dims: Object.keys(dimMap).map(function (d) { return { dim: d, count: dimMap[d].length }; })
      };
    }
  };

  // 常用别名，方便前端直接写 GLOSSARY.dei / GLOSSARY.tierOf？保持简单，不污染
  return GLOSSARY;
});
