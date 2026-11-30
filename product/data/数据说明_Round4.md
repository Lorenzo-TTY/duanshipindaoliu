# Round4 客户版数据说明：产品库 / 量表选项 / 脚本参考（v1.0）

> 生成时间：2026-11-06T19:40:02+08:00 ｜ 生成脚本：`work/product_data/build_round4_data.py` ｜ 校验脚本：`work/product_data/validate_round4_data.py`
> 数据根目录：`deliverables/product/data/` ｜ 客户版经 `/api/products` 等 **API** 访问；不直接暴露案例库。
> 本包为**示例数据 + 模板参考**，不含 Round3 案例库原始记录；Round3 的 samples.json 等保持不动。

## 1. 文件清单与大小

| 文件 | 大小 | 说明 |
|---|---:|---|
| `product_library.json` | 50.8 KB | 美妆底妆示例产品库：13 产品 / 5 品类 + 卖点/素材/人群分类法 |
| `survey_options.json` | 17.1 KB | 量表数据/映射层（M1-M8 / 26 题绑定 / 按品类场景痛点 chips / schema value→分类法别名；不复制选项文案） |
| `script_reference.json` | 35.7 KB | 脚本参考：时间轴结构 / 钩子10·证明10·机制8·CTA6 / 素材替代10 / 限制应对9 / 品类 playbook / 合规 |
| `product_library_schema.json` | 4.3 KB | 产品库 JSON Schema（draft-07 子集，backend 可校验） |
| `survey_options_schema.json` | 2.0 KB | 量表选项 JSON Schema |
| `script_reference_schema.json` | 3.4 KB | 脚本参考 JSON Schema |
| **合计** | **113.3 KB** | 约束：单文件 <2MB、合计 <2MB |

## 2. 每个文件给谁用

### 2.1 `product_library.json`（M1 产品选择 + 脚本生成）
- **前端 / 客户版**：`GET /api/products`（支持 `?category=&brand=&q=&limit=`）。M1 先选品类再选产品；产品详情展示规格/色号/卖点/适配人群/可拍素材建议/合规注意。
- **脚本引擎**：按 `product.script_hints`（推荐时长/钩子方向/关键证明/CTA 风格/形态候选）与 `material_details`（可拍素材+难度+fallback）、`selling_point_details`（卖点→证明→合规注意）生成分秒脚本。
- **商家维护**：示例库（虚构品牌），可在设置中替换为商家真实产品；`library.maintainable=true`。
- **客户边界**：不含案例库/模型/内部权重字段；`brand` 为虚构示例显示名（LUMIÈRE 等），`brand_is_sample=true`，顶层 `note` 已声明。

### 2.2 `survey_options.json`（量表选项数据，不改 survey_schema）
- **product-survey / backend**：`survey_schema.json` 是唯一文案源（选项 label/description 全在 schema）；本文件只提供 `question_bindings`（26 题 ↔ 数据组）、`value_aliases`（schema value → 产品库分类法/taxonomy id）、`problem_chips_by_category`/`by_scenario`（m2_problem 的候选 chips）、`duration_recommendation`（品类→s30/s60 选择）、`product_library_adapter`（M1 动态选项字段）。**不复制 label/description，不改 schema**。
- **个性化**：`pain_point_options_by_category`（按品类给痛点）、`pain_point_options_by_scenario`、`personalization_rules`（触发→影响题组）、`duration_recommendation_by_category`。
- **边界**：`limits` 明确 `max_extra_questions=6 / max_screens=14 / per_module_max_extra=2 / max_branch_depth=2 / llm_clarification_max=1`；每题可跳过，跳过用系统默认并在总结页标注（`defaults_policy`）。

### 2.3 `script_reference.json`（脚本模板与兜底参考，客户前端不直接展示）
- **product-script**：`timeline_structures`（30s 5 段 / 60s 8 段）、`hook_patterns/proof_patterns/mechanism_patterns/cta_patterns`（模板+示例+avoid+合规）、`material_alternatives`（"没有素材→替代方案"）、`limitation_playbook`（不露脸/光线差/无场地/时间紧等应对）、`category_playbooks`（5 品类默认时长/形态/钩子/证明/机制/CTA/风险）、`compliance_blacklist`（绝对化/医疗化/禁用承诺+替代说法）、`sentence_slots`（模板槽位候选词）、`data_insights`（聚合洞察+行动建议）。
- **product-backend**：`brief_bridge` / 脚本兜底生成可直接读取；`GET /api/products` 不返回本文件。
- **脱敏**：由 54 条公开投放视频的**结构化聚合统计** + daoliu-quant references 提炼；已去除 fid、品牌、单条原始记录与逐字文案；仅保留结构类型/句式方向/聚合结论。

## 3. 字段字典

### 3.1 `product_library.json`
| 字段 | 类型 | 说明 |
|---|---|---|
| `schema_version` | str | 数据版本（1.0.0） |
| `updated` | str | 更新日期 |
| `note` | str | 示例库声明（虚构品牌、商家可维护、以商家信息为准） |
| `library` | obj | `type=example_library` / `maintainable=true` / `brand_is_sample=true` / `brand_note` / `customer_visible=true` |
| `categories[]` | obj | `id`(foundation/cushion/powder/primer/concealer) / `name` / `aliases` / `default_selling_points` / `default_proof` / `duration_recommendation_s` / `description` |
| `brands[]` | obj | `id` / `name`（虚构示例） / `is_sample` |
| `price_bands[]` | obj | `id` / `label` / `min` / `max` |
| `skin_types[]` `skin_tones[]` | obj | 肤质 / 肤色分类 |
| `spec_fields[]` | obj | 规格字段定义（size/texture/finish/coverage/spf/wear_claim） |
| `selling_point_taxonomy[]` | obj | 卖点标签：`id/label/categories/proof_options/guard`（合规注意） |
| `material_suggestion_taxonomy[]` | obj | 可拍素材类型：`id/label/desc/difficulty/fallback` |
| `audience_taxonomy[]` / `scene_taxonomy[]` | obj | 人群 / 场景分类 |
| `compliance` | obj | `global_notes[]` / `customer_disclaimer` |
| `products[]` | obj | 产品（见下） |
| `total` | int | 产品数（13） |

**`products[]` 每项**：`id`（`p_*`）/ `brand` / `brand_is_sample` / `name` / `line` / `category`（id）/ `category_name` / `price_band`（展示字符串）/ `price_band_id` / `specs[]{name,sku}` / `shades[]{code,name,tone,fit}` / `selling_points[]`（展示字符串）/ `selling_point_details[]{tag,label,proof,guard}` / `target_audience[]` / `target_skins[]` / `skin_tones[]` / `scene[]` / `pain_points[]` / `materials_suggestion[]` / `material_details[]{type,how,difficulty,fallback}` / `compliance_notes[]` / `script_hints{recommended_duration_s,hook_directions,key_proof,cta_style,archetype_candidates,preferred_duration_s,preferred_archetypes,key_proofs}` / `source`。

**M1 动态选项适配字段**（survey_schema options_dynamic.source=product_library）：`category_label` / `price_band_enum`（under_60/60_120/120_300/over_300/unknown）/ `price_band_label` / `specs[]{id,label}` / `spec_summary`。

### 3.2 `survey_options.json`
| 字段 | 说明 |
|---|---|
| `alignment_policy` | 对齐规则：schema 是唯一文案源、本文件不复制 label/description、不重复品类画像 |
| `survey_schema` | `path/survey_id/schema_version/modules/questions`（生成时读取 schema 并校验） |
| `alignment_policy` | 对齐规则：schema 为唯一文案源、本文件不复制 label/description、品类画像不重复 |
| `survey_schema` | `path/survey_id/schema_version/modules/questions`（生成时读取 schema 校验） |
| `question_bindings{qid:{group,usage}}` | 26 题 ↔ 数据组绑定（M1-M8 全覆盖） |
| `problem_chips_by_category` | 品类→痛点建议 chips（foundation/cushion/powder/primer/concealer） |
| `problem_chips_by_scenario` | 场景→痛点建议 chips |
| `value_aliases` | schema value → 产品库分类法/taxonomy id（m3_pick/m4_materials/m5_offer/m7_shooting/m8_* 等） |
| `duration_recommendation` | 品类→首选 s60/s30（对齐 schema category_profiles.duration_seconds） |
| `product_library_adapter` | M1 动态选项字段说明（来自 product_library.products[]） |
| `binding_check` / `schema_value_enums` | 生成时对 schema 的校验结果与枚举镜像（仅引用，不复制文案） |

### 3.3 `script_reference.json`
| 字段 | 说明 |
|---|---|
| `timeline_structures.{30s,60s}` | 分秒段：`stage/label/start/end/purpose/ratio_hint/must[]` |
| `hook_patterns[]` | `id/label/archetypes/best_categories/template/example/avoid[]/proof_followup` |
| `proof_patterns[]` | `id/label/types/requirement/script_usage/fallback` |
| `mechanism_patterns[]` | `id/label/template/compliance` |
| `cta_patterns[]` | `id/mode(live_now/upcoming/undecided/any)/template/timing_s/compliance` |
| `material_alternatives[]` | `need/if_missing/alternative/notes` |
| `limitation_playbook[]` | `limitation/label/impact/workaround/timeline_adjust` |
| `category_playbooks{5 品类}` | 默认时长/形态/钩子/证明/机制/CTA/卖点/痛点/风险 |
| `compliance_blacklist` | `absolute_terms/medical_terms/forbidden_claims/replacements[]/activity_rules/platform_rules` |
| `sentence_slots` | 模板槽位候选词（audience/pain/product_form/proof/gift/time） |
| `data_insights[]` | 聚合洞察 `insight/action/confidence/source_label` |

## 4. 示例库声明、脱敏与合规

1. **示例库**：产品库品牌为虚构示例（LUMIÈRE / AURORA / VELVETINE / DEWLAB / SOIE / PÉTALE / MIRRORÉ / CLOUD9），产品名/规格/色号/价格/宣称均为演示资料；上线前须由商家替换为真实信息（`library.maintainable=true`）。UI 的 M1 帮助文案应写"当前为示例产品库，可在设置里维护"。
2. **脱敏**：`script_reference.json` 来自 54 条公开投放视频的结构化聚合与 skill 参考文档，**不含 fid、品牌、单条原始记录、逐字文案**；`data_insights` 只保留聚合结论。
3. **合规**：产品级 `compliance_notes` + 全局 `compliance.global_notes` + `script_reference.compliance_blacklist` 三层；价格/赠品/活动时间必须商家确认；不得绝对化/医疗化/承诺成交或 ROI。
4. **客户版边界**：客户版通过 `/api/products`（产品库）、`/api/survey/schema`（量表）等 API 访问；**不直接暴露案例库 `samples.json`、模型口径、skill 评测**。本包中 `script_reference.json` 为引擎参考数据，客户前端不展示。

## 5. 一致性校验

```bash
python work/product_data/validate_round4_data.py
```

校验项：3 个 JSON 对各自 Schema 合法；产品数 ≥12 且 5 品类全覆盖、id 唯一、必填字段完整；question_bindings 覆盖 26 题、schema 枚举对齐、problem chips 5 品类、duration 推荐 5 品类；脚本参考分段时间不重叠、pattern 数量、5 品类 playbook、合规词表非空；无本机绝对路径；无案例库泄露（无 fid 字段/无真实品牌/无长文案）；单文件 <2MB、合计 <2MB。结果输出 PASS/FAIL 与逐项差值。

## 6. 维护说明

1. 产品库可由商家替换：保持 `products[].id` 唯一、`category` 用 5 个枚举 id、`selling_points` 用 `selling_point_taxonomy` 的 label；新增品类需同步 `categories` 与 `survey_options.categories`。
2. 量表选项数据只做数据/映射、**不改 survey_schema**；若 survey 题 id 变化，只需更新 `question_bindings` 与 `value_aliases`。
3. 脚本参考的模板/合规词表更新后需重跑校验；不得加入案例库原始记录。
4. Round3 数据（`samples.json/model_spec_ui.json/frozen_metrics.json/featured_cases.json/assets/`）保持不动，客户版不直接展示。
