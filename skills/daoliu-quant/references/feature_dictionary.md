# 特征字典（feature dictionary）· daoliu-quant

> 本文件由 `config/feature_registry.json` 自动生成，**不要手改**（改注册表后重跑 `work/skill/gen_feature_dictionary.py`）。
> 特征 id 是全链路唯一标识；`source` 表示证据来源：rubric:text=文本语义编码、rubric:visual=画面语义编码、
> auto:visual=像素自动计算、derived=脚本派生、input=客户输入。`extraction`=script 表示脚本确定性给出，agent 可复核；
> agent 表示必须由 agent 按 rubric 填表；both 表示脚本给初值、agent 可覆盖。

## 维度总览

| 维度 | 名称 | 权重先验（通用评分卡） | 说明 |
|---|---|---:|---|
| hook | 钩子力 | 0.8 | 前 3 秒钩子强度 + 钩子类型先验 + 前3秒画面类型先验（主模型权重 0.8） |
| pain | 痛点人群匹配 | 0.0 | 痛点具象度/人群点名/色号适配；仅诊断（方向不稳定） |
| proof | 价值证明力 | 0.0 | 证明力/演示证据/画面演示；仅诊断 |
| mech | 转化机制力 | 0.0 | 机制强度/赠品/价格锚点；仅诊断 |
| cta | 进房引导力 | 0.0 | 进房指令强度/明确指令/视觉 CTA；仅诊断（本样本方向为负） |
| struct | 结构效率 | 0.0 | 阶段完整度/卖点聚焦/画面节奏；仅诊断 |
| visual | 画面说服力 | 0.2 | 产品可见度/出镜比例/画面质感（主模型权重 0.2） |
| coupling | 图文一致性（耦合） | 0.0 | 仅增量检验，不进总分 |
| context | 上下文与数据质量 | 0.0 | 不参与打分，用于置信度与披露 |

## 特征明细

### hook · 钩子力（8 个特征）

| 特征 id | 名称 | 类型/取值 | 来源 | 提取 | 缺失默认 | 说明 |
|---|---|---|---|---|---|---|
| `hook_type` | 钩子类型 | enum: 悬念反转 / 真人体验背书 / 剧情场景 / 优惠稀缺前置 / 痛点直击 / 效果展示 / 其他弱关联 / 无文案 | rubric:text | both | 无文案 | 按开场前 3 秒主要手法归类，允许多手法时取主导。 |
| `hook_strength` | 钩子强度 | ordinal [0, 3] | rubric:text | both | 1 | 0 无/弱；1 平铺直叙但相关；2 明确痛点/悬念/利益；3 强冲突/强反差/强点名/强利益前置。 |
| `audience_callout` | 人群点名 | binary | rubric:text | both | 0 | 是否点名具体人群（黄黑皮/油皮/30+/手残党/宝妈…）。 |
| `pain_point` | 痛点具象度 | ordinal [0, 2] | rubric:text | both | 1 | 0 无；1 泛泛（脱妆卡粉）；2 具象场景（约会前卸妆被嫌弃、鼻翼卡粉斑驳）。 |
| `first3s_face` | 前3秒出现人脸 | binary | rubric:visual | agent | null | 0-3s 帧内是否出现清晰人脸。 |
| `first3s_product` | 前3秒出现产品 | binary | rubric:visual | agent | null | 0-3s 帧内是否出现产品。 |
| `first3s_visual` | 前3秒画面类型 | enum: 真人口播 / 产品特写 / 上妆演示 / 效果对比 / 剧情场景 / 纯文字/标题卡 / 使用场景 / 其他 | rubric:visual | agent | null | 前 3 秒主导画面类型。 |
| `av_visual_dynamics_0_3` | 前3秒画面动态代理（自动） | ratio [0, 1] | auto:visual | script | null | 0.5*norm(cut_rate_0_3,0,1)+0.3*norm(colorfulness_0_3,.05,.30)+0.2*norm(mean_abs_diff_0_3,.05,.25)；仅当无画面语义时作为 fallback。 |

### proof · 价值证明力（13 个特征）

| 特征 id | 名称 | 类型/取值 | 来源 | 提取 | 缺失默认 | 说明 |
|---|---|---|---|---|---|---|
| `product_intro_type` | 产品介绍类型 | enum: 效果实测对比 / 教程演示 / 功能机制 / 颜色场景 / 使用经历背书 / 多产品介绍 / 福利主导证据不足 / 无产品介绍 | rubric:text | both | 无产品介绍 | S2 阶段主导的产品价值呈现方式。 |
| `has_demo_proof` | 有演示/实测 | binary | rubric:text | both | 0 | 效果实测/对比演示/教程演示任一。 |
| `has_ingredient_tech` | 有成分/技术 | binary | rubric:text | both | 0 | 具体成分/技术名词（磁吸成膜/油包水/四重植萃/精华肽…）。 |
| `has_specific_number` | 有具体数字 | binary | rubric:text | both | 0 | 具体参数/数字（30秒成膜、45g、持妆8h…）。 |
| `has_comparison` | 有对比 | binary | rubric:text | both | 0 | 与竞品/旧版/半边脸/前后对比。 |
| `self_use_evidence` | 自用/回购证据 | binary | rubric:text | both | 0 | 自用/回购/身边人使用等信任状。 |
| `shade_or_fit` | 色号/肤质适配 | binary | rubric:text | both | 0 | 肤色/色号/肤质匹配（橄榄皮→GL05、自然白、油皮…）。 |
| `proof_strength` | 证明力 | ordinal [0, 3] | rubric:text | both | 1 | 0 无；1 单一弱证明；2 有演示或成分；3 实测+对比+具体数据或多重证明。 |
| `product_visibility` | 产品可见度 | ordinal [0, 3] | rubric:visual | agent | null | 0 无；1 出现但小；2 手持/近景；3 特写+包装展示。 |
| `demo_type` | 画面演示类型 | enum: 上妆过程 / 试色对比 / 持妆/防水测试 / 质地展示 / 教程步骤 / 无演示 | rubric:visual | agent | 无演示 | 画面侧主导演示类型。 |
| `demo_presence` | 有画面演示 | binary | rubric:visual | agent | 0 | 画面出现上妆/试色/测试/质地等演示。 |
| `before_after` | 前后/半边脸对比 | binary | rubric:visual | agent | 0 | 画面出现前后对比或半边脸对比。 |
| `av_demo_proxy` | 演示画面代理（自动） | ratio [0, 1] | auto:visual | script | null | norm(cut_rate_all, 0, 0.8)；仅当无画面语义时作为 fallback。 |

### mech · 转化机制力（9 个特征）

| 特征 id | 名称 | 类型/取值 | 来源 | 提取 | 缺失默认 | 说明 |
|---|---|---|---|---|---|---|
| `has_gift_bundle` | 赠品/套装 | binary | rubric:text | both | 0 | 赠品/套装/买赠/拍一发多。 |
| `has_price_anchor` | 价格锚点 | binary | rubric:text | both | 0 | 具体价格/原价对比/折扣数字。 |
| `has_capacity_value` | 容量/件数折算 | binary | rubric:text | both | 0 | 容量/克重/件数折算（平均一件 40 多、30ml vs 50ml）。 |
| `has_urgency` | 紧迫/稀缺 | binary | rubric:text | both | 0 | 限时/限量/仅此一场/错过等一年。 |
| `has_trial_guarantee` | 试用/退货保障 | binary | rubric:text | both | 0 | 试用装/退货保障/先试色。 |
| `has_experience_recommend` | 推荐背书 | binary | rubric:text | both | 0 | 达人/明星/化妆师/朋友推荐背书。 |
| `mechanism_strength` | 转化机制强度 | ordinal [0, 3] | rubric:text | both | 1 | 0 无明确购买推动；1 单一机制；2 双机制；3 多机制叠加+强紧迫/稀缺。 |
| `price_offer_sticker` | 价格/优惠贴片 | binary | rubric:visual | agent | null | 画面出现价格/优惠/赠品贴片。 |
| `countdown_or_urgency` | 倒计时/限时视觉 | binary | rubric:visual | agent | null | 画面出现倒计时/限时视觉。 |

### cta · 进房引导力（9 个特征）

| 特征 id | 名称 | 类型/取值 | 来源 | 提取 | 缺失默认 | 说明 |
|---|---|---|---|---|---|---|
| `cta_live_instruction` | 进房指令 | binary | rubric:text | both | 0 | 明确“进直播间/来直播间/点进直播间/直播间见”。 |
| `cta_time_info` | 直播时间信息 | binary | rubric:text | both | 0 | 直播时间点/日期。 |
| `cta_urgency` | CTA 紧迫感 | binary | rubric:text | both | 0 | 现在/马上/赶紧/仅今天。 |
| `cta_exclusive` | 直播间专属 | binary | rubric:text | both | 0 | 直播间专属/专属福利/赠品只在直播间。 |
| `cta_strength` | 引导强度 | ordinal [0, 3] | rubric:text | both | 1 | 0 无；1 暗示；2 明确进房指令；3 进房指令+时间/紧迫/专属福利。 |
| `live_guide_visual` | 引导类视觉 | binary | rubric:visual | agent | null | 箭头/进直播间贴片/福利预告/直播时间等视觉。 |
| `live_room_visual_cue` | 直播间视觉线索 | binary | rubric:visual | agent | null | 画面出现直播间/主播/购物车/进房引导。 |
| `visual_cta_strength` | 视觉引导强度 | ordinal [0, 3] | rubric:visual | agent | null | 0 无；1 有产品无行动提示；2 价格/福利贴片；3 福利贴片+进房指令/箭头/时间。 |
| `first_cta_time_s` | 首个 CTA 出现时间（秒） | seconds [0, 600] | derived | script | null | 越早给出行动理由越好（但与钩子质量权衡）。 |

### struct · 结构效率（13 个特征）

| 特征 id | 名称 | 类型/取值 | 来源 | 提取 | 缺失默认 | 说明 |
|---|---|---|---|---|---|---|
| `stage_completeness` | 四阶段完整度 | ordinal [0, 4] | derived | script | null | S1 钩子/S2 产品/S3 机制/S4 引导 齐备数。 |
| `hook_share` | 钩子时长占比 | ratio [0, 1] | derived | script | null | S1 时长 / 总时长。 |
| `intro_share` | 产品介绍时长占比 | ratio [0, 1] | derived | script | null | S2 时长 / 总时长。 |
| `cta_share` | 机制+引导时长占比 | ratio [0, 1] | derived | script | null | (S3+S4) 时长 / 总时长。 |
| `benefit_led_weak_product` | 福利主导证据不足 | binary | derived | both | 0 | 福利机制多但产品证明弱（proof_strength<=1 且 mechanism_strength>=2）。 |
| `info_focus` | 卖点聚焦度 | ordinal [0, 2] | rubric:text | both | 1 | 0 堆砌多卖点；1 一般；2 单点打透。 |
| `colloquial_style` | 口语化 | binary | rubric:text | both | 0 | 口语化/对话感强（姐妹/家人们/你们）。 |
| `repetition_emphasis` | 重复/排比强调 | binary | rubric:text | both | 0 | 关键句重复/排比强调。 |
| `v_text_consistency` | 视觉-口播一致性 | ordinal [0, 3] | rubric:visual | agent | null | 0 画不对题；1 弱相关；2 基本同步；3 强同步。 |
| `proof_moment_visual` | 证明时刻 | binary | rubric:visual | agent | 0 | 是否存在上脸效果/刮蹭测试/前后对比等“证明时刻”。 |
| `first_product_time_s` | 产品首次出现时间（秒） | seconds [0, 600] | derived | script | null | 口播中第一次出现产品/品牌的时间。 |
| `first_price_time_s` | 价格首次出现时间（秒） | seconds [0, 600] | derived | script | null | 口播中第一次出现具体价格/机制的时间。 |
| `av_pace_proxy` | 节奏代理（自动） | ratio [0, 1] | auto:visual | script | null | norm(cut_rate_all, 0, 0.9)；仅当无画面语义时作为 fallback。 |

### visual · 画面说服力（15 个特征）

| 特征 id | 名称 | 类型/取值 | 来源 | 提取 | 缺失默认 | 说明 |
|---|---|---|---|---|---|---|
| `face_presence` | 真人出镜程度 | ordinal [0, 2] | rubric:visual | agent | null | 0 无真人；1 单一真人；2 多人物/剧情。 |
| `face_frame_ratio` | 出镜比例 | ratio [0, 1] | rubric:visual | agent | null | 关键帧中真人出镜的比例（0-1）；画面说服力维度核心特征（model_spec v_face_frame_ratio）。 |
| `person_demo` | 真人演示 | binary | rubric:visual | agent | 0 | 真人出镜演示上妆/试色。 |
| `scene` | 场景 | enum: 居家 / 棚拍/纯色背景 / 车内 / 直播间现场 / 户外/街拍 / 剧情场景 / 其他 | rubric:visual | agent | 其他 | 主导拍摄场景。 |
| `subtitle_presence` | 有口播字幕 | binary | rubric:visual | agent | null | 画面是否有口播字幕。 |
| `subtitle_density` | 字幕密度 | ordinal [0, 3] | rubric:visual | agent | null | 0 无；1 少；2 中；3 满屏大字/常驻。 |
| `title_card` | 标题卡/花字 | binary | rubric:visual | agent | null | 标题卡/花字/大字报。 |
| `brand_logo_visual` | 品牌/产品名可见 | binary | rubric:visual | agent | null | 品牌/产品名 LOGO 可见。 |
| `visual_quality_score` | 画面质量 | ordinal [1, 3] | rubric:visual | agent | 2 | 1 粗糙（糊/暗/杂）2 一般 3 精致（打光/构图/清晰）。 |
| `brightness` | 亮度（自动） | ratio [0, 1] | auto:visual | script | null | 帧平均亮度（0-1）。 |
| `colorfulness` | 色彩丰富度（自动） | ratio [0, 1] | auto:visual | script | null | 帧平均 colorfulness（0-1）。 |
| `sharpness` | 清晰度（自动） | ratio [0, 1] | auto:visual | script | null | 拉普拉斯方差归一化后的清晰度（0-1）。 |
| `cut_rate` | 镜头切换率（自动） | continuous [0, 5] | auto:visual | script | null | 相邻采样帧差异超阈值的比例（次/秒）。 |
| `visual_pace` | 画面节奏 | ordinal [1, 3] | rubric:visual | both | 2 | 1 慢（长镜头/静态图）2 中 3 快（快剪/多镜头）。 |
| `closeup_ratio` | 近景/特写占比（自动） | ratio [0, 1] | auto:visual | script | null | 中心区域人脸/肤色占比高的帧比例（近景代理）。 |

### context · 上下文与数据质量（9 个特征）

| 特征 id | 名称 | 类型/取值 | 来源 | 提取 | 缺失默认 | 说明 |
|---|---|---|---|---|---|---|
| `has_transcript` | 是否有口播文案 | binary | input | script | 0 | 无文案时文本维度全部缺失，只能走画面降级评分。 |
| `duration_s` | 视频时长（秒） | continuous [0, 600] | input | script | null | 用于结构占比与节奏判断。 |
| `word_count` | 口播字数 | count [0, 5000] | derived | script | null | 按中文有效字符数统计，不含标点/时间戳。 |
| `speech_rate` | 语速（字/秒） | continuous [0, 12] | derived | script | null | word_count / duration_s。 |
| `transcript_quality` | 文案质量等级 | ordinal [1, 3] | input | both | 2 | 1 差（错漏多/无时间轴）2 中 3 好（人工核过时间轴）。 |
| `paid_ratio` | 付费占比（输入） | ratio [0, 1] | input | script | null | 场次付费流量占比，用于敏感性/混杂披露；样本内与视频引流占比相关高，不参与打分。 |
| `platform_penetration` | 平台主穿透率（输入） | ratio [0, 1] | input | script | null | 直播间承接效率协变量；注意与视频引流占比构念不同，严禁混作 Y。 |
| `live_viewers` | 直播观看人次（输入） | count [0, 1000000000] | input | script | null | 用于引流规模预估。 |
| `video_exposure` | 短视频当日曝光量（输入） | count [0, 1000000000] | input | script | null | 流量能力指标，不进导流 Y；用于规模 context。 |

## 缺失与默认值约定

- `missing_default = null`：缺失即视为没有观测，**不参与打分**（按维度 missing_policy 重归一化），不是 0 分。
- `missing_default` 非 null：agent 填表时的建议缺省（如无文案时 `hook_type=无文案`）；脚本不会擅自补。
- `status=auto_suggested`：脚本代理值（无 agent 语义时），置信度 ≤0.45，报告中标注。
- 证据要求：rubric 语义特征应带 `evidence`（原句/帧路径/时间戳）；无证据的高置信度断言视为不合格。

## 与 rubric 的对应

- 文本字段对应 `work/rubrics/text_rubric.md`（S1 钩子 / S2 产品 / S3 机制 / S4 引导 / 结构效率）。
- 画面字段对应 `work/rubrics/visual_rubric.md`（V1 前3秒 / V2 人物 / V3 产品演示 / V4 文字贴片 / V5 节奏质量 / V6 一致性 / V7 导流视觉线索）。
- 目标变量口径见 `references/metric_definitions.md`；模型方法见 `references/model_method.md`。

