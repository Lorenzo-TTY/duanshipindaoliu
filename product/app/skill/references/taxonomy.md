# 内容分类体系（taxonomy）· daoliu-quant v2

> Round2 两轴分类：**内容形态 K1-K6（怎么讲）× 导流意图 A/B/C（要不要进房）**。
> 规则配置在 `config/archetypes.yaml`，类内权重在 `config/weights/class_weights.yaml`，执行器 `scripts/classify_video.py`。
> 依据：`work/rubrics/round2_multi_factor_framework.md` §三；与 report_B 的七类钩子/产品/CTA 分类做对照映射。

## 1. 轴 1：内容形态（K1-K6）

| 类 | 名称 | 定义 | report_B 对照 | 主要信号 |
|---|---|---|---|---|
| K1 | 利益机制型 | 价格/赠品/紧迫前置，机制密集，产品证明弱 | 福利主导、产品证据不足；优惠稀缺前置 | mechanism_strength≥2、gift/price/urgency、product_intro=福利主导证据不足、benefit_led_weak_product |
| K2 | 效果证明型 | 测评/对比/实测/成分机制，证明密集 | 效果实测/对比；功能/机制 | proof_strength≥2、has_demo_proof、has_comparison、demo_type（测试/试色/上妆）、product_intro（效果实测/功能机制） |
| K3 | 教程演示型 | 教程步骤/上妆教学 | 教程演示 | demo_type=教程步骤、product_intro=教程演示、has_demo_proof、stage_completeness |
| K4 | 剧情情绪型 | 剧情/冲突/悬念/话题 | 剧情场景；悬念/反转 | hook_type∈{剧情场景,悬念反转}、scene/first3s_visual=剧情场景、pain_point≤1 |
| K5 | 真人种草型 | 真人体验/背书/分享 | 真人体验/背书；使用经历/背书 | self_use_evidence、hook_type=真人体验背书、has_experience_recommend、face_presence、person_demo |
| K6 | 无口播/纯画面型 | BGM+字幕+产品展示 | 无文案型 | has_transcript=0、word_count≤12、hook_type=无文案、subtitle_presence |

**判定方式**：每类有若干带权 signal（配置见 `archetypes.yaml`），命中累加得分；softmax（temperature=1.6）归一化得置信度；
最高分需 ≥min_score，否则标 `CLASS_LOW_CONFIDENCE` 并提示人工复核。多个类可同时有分，输出 top ranking 供审计。

## 2. 轴 2：导流意图（A/B/C）

| 意图 | 名称 | 定义 | 主要信号 |
|---|---|---|---|
| A | 强进房 | 明确进房指令 + 时间/专属福利（S4 完整） | cta_live_instruction、cta_strength≥2、cta_time_info、cta_exclusive、live_guide_visual、visual_cta_strength≥2 |
| B | 弱进房 | 只挂车/去拍/去搜，无进房指令 | cta_strength≥1 且 cta_live_instruction=0、cta_urgency、live_room_visual_cue |
| C | 无导流意图 | 纯种草，无任何行动指令 | cta_strength=0、cta_live_instruction=0、cta_urgency=0、cta_exclusive=0 |

> 意图是**独立轴**：K1-6 描述“内容长什么样”，A/B/C 描述“有没有把人往直播间送”，两者组合决定类内权重与建议优先级。
> 例：K1×A=福利机制且强进房（导流链路完整）；K2×C=纯测评无行动指令（内容好但不导流，需重点补 CTA）。

## 3. 类内权重（效果维度与内容因子）

维度权重（Round2 设计稿 §3.2 先验，`config/weights/class_weights.yaml`）：

| 类 | D-A 份额 | D-B 效率 | D-C 规模承接 | D-D 流量能力 |
|---|---:|---:|---:|---:|
| K1 | 0.45 | 0.15 | 0.30 | 0.10 |
| K2 | 0.30 | 0.30 | 0.30 | 0.10 |
| K3 | 0.25 | 0.35 | 0.30 | 0.10 |
| K4 | 0.35 | 0.20 | 0.35 | 0.10 |
| K5 | 0.35 | 0.25 | 0.30 | 0.10 |
| K6 | 0.30 | 0.30 | 0.30 | 0.10 |

内容因子（F1 钩子/F2 证明/F3 机制/F4 画面/F5 结构）在类内软偏移 Δ：K1 机制↑、K2 证明↑、K3 结构↑、K4 钩子↑、K5 均衡、K6 画面↑；
统一公式 `W = softmax(log(prior) + Δ_k + intent_modifier)`，Δ 上限 ±0.15，先验为主、数据只做方向校正。

## 4. 与分类体系相关的实现

- `scripts/classify_video.py`：输入 `04_feature_vector.json`，输出 `07_classify.json`（类别/意图/置信度/证据/权重向量/ranking）。
- 分类**先于**评分：`score.py --engine v2`（或 `pipeline.py --engine v2`）使用类内权重计算多因子 DEI。
- 类内建议：`config/class_advice.yaml`（类别 × 意图 × 维度缺口），`scripts/advice_v2.py` 生成 P0/P1 建议。
- 测试：`tests/test_v2.py::TestClassifyGolden`（10 条 golden：5 条真实样例 + 5 条合成模式）。

## 5. 验证状态（诚实）

- 当前类别/意图为**规则法**，golden 期望是“规则设计值”（可审计 evidence），**不是人工金标**；后续需 agent 抽样复核升级。
- 类内样本量小（K1/K2 较多，K3-K6 少）：类内权重以理论先验为主，`config/weights/*.yaml` 标 `placeholder`。
- 与 report_B 的映射是**语义映射**，非同一套编码表；report_B 的分类可用于人工对照，但不作为训练标签。
- TODO(model_spec_v2)：类别判定阈值/置信度温度可用 modeler 的 54 条人工/聚类标签校准；类内 Spearman 方向不符时 Δ 标“待验证”。
