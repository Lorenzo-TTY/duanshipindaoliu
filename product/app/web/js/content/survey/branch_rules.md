# 自适应量表分支规则与边界（branch_rules）

> 自动生成自 `survey_schema.json` v1.0.0（生成时间 2026-11-07 00:37）+ 参考引擎 `work/product_survey/survey_engine.py`。
> 一句话：**8 个基础题必答 + 单条路径最多 6 个条件追问（含 LLM 澄清问），即 ≤14 屏；每模块 ≤2 追问、深度 ≤2；触发不到/预算不够就不问，一律走系统默认并在总结页标注。**

> **入口是可选的（R6）**：量表不强制、不阻塞——不填也能直接上传视频做诊断；随时退出自动保存草稿；完成后 CTA 为「生成脚本 / 保存到我的视频（待拍）」。导航/页面标题统一为「量表填写」。

## 1. 硬边界（单条填写路径口径）

| 约束 | 值 | 强制方式 | 测试证据 |
|---|---|---|---|
| 总屏数（不含欢迎/总结） | ≤ 14 | 引擎出题前预算检查 | 6,561 条代表路径 max=14 |
| 基础题 | 8（每模块 1 题） | 固定顺序 M1→M8 | 全部路径 8 题必答 |
| 条件追问 | ≤ 6 | 全局追问计数 | max=6 |
| 每模块追问 | ≤ 2 | 模块计数 | max=2 |
| 追问深度 | ≤ 2（基础→追问→追问） | depth 字段 + 父题已答才会触发 | max=2 |
| LLM 澄清问 | ≤ 1，且**计入 6 追问/14 屏** | `llm_clarify_counts_toward_followups=true`；追问=6 时禁止 | C49 |
| 同一事实 | 只问一次 | 追问 fact 不重复；模拟 0 真重复 | P1–P7 穷举 |

## 2. 出题与调度算法（前后端同构）

```text
for 模块 in [M1..M8]:
    出基础题（必答；必含中立选项：还没定/暂无/没什么限制/系统推荐）
    把该模块触发条件成立的追问按模式入队：
      immediate = (!defer and priority >= 80)      # 用户主动选择的、关键信息
      deferred  = (defer or priority < 80)          # 补充类，8 个基础题后再补问
    while 有 ready 的 immediate 追问（按 priority↓, module↑, depth↑）:
        if 追问数 < 6 且 模块追问 < 2 且 depth <= 2 且 (reserve_child_slot 时剩余额度 >= 2):
            出题
        else: 不展示 → 用默认 → branch_trace{shown:false, reason:budget_cap}
8 个基础题答完后：按 priority↓ 补问 deferred 追问（同样受 6/2/2 预算约束）
→ 总结页（不计屏）→ 生成 brief
```

- **无法求值的条件一律按 false**（不追问），保证永不无限追问。
- **reserve_child_slot**：`m2_persona`、`m5_confirm` 只在剩余额度 ≥2 时提问，保证其深度 2 子题（`m2_problem`/`m5_details`）也能问到，避免“确认了却没地方写细节”。
- **确定性**：同一答案序列两次运行出题顺序与 brief（除 id/时间）完全一致（测试 C06/C07）。
- **预算截断**：被截断的追问写 `brief.budget.capped_followups[]`，总结页以“系统默认”展示，用户可点开补填。
- **答案失效**：修改前面答案时，依赖它的后续答案标 `stale`（总结页“需确认”），不静默删除。

## 3. 追问规则表（触发 → 追问 → 默认；共 18 个追问定义）

| 追问 id | 模块 | 深度 | 优先级 | 模式 | 触发条件 | 追问内容 | 默认（跳过/预算不足） |
|---|---|---|---|---|---|---|---|
| `m1_pick_product` | M1 | 1 | 90 | 立即 | m1_product eq library | 选哪一款？ | 系统推荐款 |
| `m1_custom_category` | M1 | 1 | 88 | 立即 | m1_product eq custom | 这款产品属于哪一类？ | 按底妆通用（系统默认） |
| `m1_update_note` | M1 | 1 | 81 | 立即 | m1_product eq update | 这次更新了什么？ | 这次不单独讲更新点 |
| `m1_spec` | M1 | 2 | 62 | 延迟 | m1_pick_product 已填写 且 m1_pick_product neq __system_recommend__ | 这次的规格 / 色号是哪个？ | 按主推规格 |
| `m1_custom_price` | M1 | 2 | 54 | 延迟 | m1_custom_category 已填写 | 大概在什么价位？ | 不方便说（系统默认不写价格） |
| `m2_persona` | M2 | 1 | 90 | 立即 | m2_audience eq specific | 主要是哪类人？ | 按产品类型的推荐人群 |
| `m2_problem` | M2 | 2 | 88 | 立即 | m2_persona 已填写 | 这类顾客最想解决的一个问题是什么？ | 系统默认（按产品类型的常见困扰） |
| `m3_emphasis` | M3 | 1 | 83 | 立即 | m3_selling eq emphasis | 你最想讲的那一点是什么？ | 系统默认（按产品类型推荐卖点） |
| `m3_pick` | M3 | 1 | 82 | 立即 | m3_selling eq pick | 勾选你想讲的卖点（最多 3 个） | 系统推荐卖点 |
| `m3_concern` | M3 | 2 | 58 | 延迟 | m3_emphasis 已填写 | 顾客下单前最担心什么？ | 没什么顾虑 |
| `m4_demo` | M4 | 1 | 84 | 立即 | m4_materials 已填写 且 m4_materials not_contains none | 这些素材里，实际能拍到哪几个动作？（可多选） | 系统默认（按素材推荐拍法） |
| `m5_confirm` | M5 | 1 | 95 | 立即 | m5_offer contains_any [price、gift、bundle、coupon、lottery] | 这些活动信息现在能确定吗？ | 还没定（不写数字） |
| `m5_details` | M5 | 2 | 92 | 立即 | m5_confirm in [confirmed、draft] | 把活动细节写一下 | 未填写活动细节（不写数字） |
| `m6_start_time` | M6 | 1 | 86 | 立即 | m6_live_status eq preview | 预计什么时候开播？ | 还不确定（不写具体时间） |
| `m7_noface_presentation` | M7 | 1 | 84 | 立即 | m7_shooting contains face_no | 不露脸的话，用哪种方式拍？ | 听系统推荐 |
| `m8_notes` | M8 | 1 | 90 | 立即 | m8_duration_style eq notes | 有必须说、或绝对不能说的吗？ | 没有特别要求 |
| `m8_custom_duration` | M8 | 1 | 82 | 立即 | m8_duration_style eq custom | 想要多长？ | 听推荐（按产品自动选） |
| `m8_custom_style` | M8 | 2 | 60 | 延迟 | m8_custom_duration 已填写 | 更想要哪种风格？ | 听推荐（按产品自动选） |

## 4. 个性化规则（题干/选项随前置答案变化）

解析顺序：`answers → product_library_meta → category_profiles → defaults_catalog`。条件叶子与 depends_on 同语法（`fact` 代替 `question` 即为个性化条件）。

| 机制 | 字段 | 示例 |
|---|---|---|
| 题干变体 | `title_variants` | 产品=气垫 → “这条**气垫**视频主要拍给谁看？”；产品=粉底液 → “粉底液” |
| 帮助/示例变体 | `help_variants` | 粉底液/散粉/妆前/遮瑕 → M2 痛点示例不同 |
| 选项显隐 | `options[].show_when` | 散粉：M3 卖点不显示“遮瑕力/色号/补妆不卡粉”；只有“前后对比”素材才出现“同角度对比” |
| 选项推荐 | `options[].recommended_when` / `profile_recommend` | 气垫→推荐“上班族/宝妈”；粉底液→推荐“油皮/干皮” |
| 推荐排序 | 引擎 | recommended 选项置顶并加“推荐”徽标 |
| 动态选项 | `options_dynamic` | M1 产品库选品、M1 规格/色号来自所选产品 specs |

**品类画像**（`category_profiles`）：foundation/cushion/powder/primer/concealer/other/base_makeup，各含推荐人群、推荐卖点、推荐演示、推荐时长/风格、常见痛点、钩子角度。

**个性化示例（真实规则）**：
- 产品类型=气垫/粉底液 → M2 人群选项推荐油皮/干皮/上班族；M3 卖点出现遮瑕/色号；M4 推荐上脸与前后对比
- M4 选了前后对比 → M4 演示追问出现“同角度同光线前后对比”；M7 不露脸选项推荐“场景+字幕”
- M5 有优惠且确认 → 允许写数字；未确认 → 自动生成不含数字版本
- M6=预告 → 追问开播时间；M6=直播中/未定 → 不问，CTA 用对应分支
- M8 推荐时长：粉底液/有持妆素材 → 60 秒完整演示；气垫/遮瑕 → 30 秒真实测评

## 5. options_dynamic 联调契约（产品库）

| 项 | 约定 |
|---|---|
| 数据来源 | `product_library（app/web/js/content/survey 上游 = data/product_library.json / GET /api/products）` |
| 解析顺序 | options_dynamic.source=product_library → empty_fallback → 系统推荐款 |
| 空库/接口失败 | 产品库为空或接口失败 → m1_pick_product 使用 options_dynamic.empty_fallback（系统推荐款），不阻塞 |
| 必需字段 | id、name、category、category_label、price_band、price_band_label、specs[{id,label}]、spec_summary |
| 规格色号 | m1_spec 从所选产品的 specs 生成选项；specs 为空 → 只展示“就按主推规格/不清楚” |
| brief 规则 | library 分支 brief.m1_product.product_id 为必填（非空）；系统推荐款/自定义产品时为 null |

## 6. LLM 追问边界（含在 6 个追问额度内）

- 最多 **1** 个补充澄清问题；**计入** 6 个追问与 14 屏预算（已用追问=6 时禁止）。
- 触发时机：所有基础题与规则追问结束后、生成脚本前；且已用追问数 < 6 时才有空位
- 只允许：澄清表达/偏好（风格、语气、重点、说法）
- 明确禁止：询问 schema 已覆盖的事实（产品/人群/卖点/素材/权益/直播/拍摄/时长）；要求提供隐私信息；连续追问（一次运行最多 1 问）；替商家做效果承诺
- 必须提供跳过按钮与默认值；违规问题必须返回 `question=null`（不硬问）。
- 记录：`branch_trace`（mode=llm_clarify, reason=llm_clarify）+ `brief.llm_clarify{asked,...}`；**branch_trace 不记自由文本**。
- 校验器：`survey_engine.SurveyEngine.validate_llm_question()`（事实关键词/多问号/缺跳过 一律拒绝）。

## 7. 跳过、默认值与总结页

- 基础题不可跳过，但**每题都有中立选项**（还没定/暂无/没什么限制/暂未确定/系统推荐），不算默认值。
- 追问都可跳过：跳过 → 用该题 `default` → 记入 `brief.defaulted[]` / `brief.skipped[]` → 总结页标“系统默认”。
- 预算截断的追问同样走默认，记入 `brief.budget.capped_followups[]`。
- 总结页可点击任意一行回改；`summary[].is_default` 高亮、`can_edit=true`。
- 基础题 `default` 不预选（`flow.base_default_policy.preselect=false`），避免静默默认。

## 8. 条件语法（服务端/前端同构）

```json
{"question":"m2_audience","op":"eq","value":"specific"}
{"all":[{"question":"m4_materials","op":"exists"},
        {"question":"m4_materials","op":"not_contains","value":"none"}]}
{"any":[{"question":"m5_offer","op":"contains","value":"price"},
        {"question":"m5_offer","op":"contains","value":"gift"}]}
{"fact":"product.category","op":"in","value":["cushion","foundation"]}   // 仅个性化
```

- 算子：`eq / neq / in / not_in / exists / truthy`；多选另有 `contains / contains_any / not_contains / not_contains_any`。
- 组合：`all / any / not`。`depends_on` 只用 `question` 叶子；`fact` 叶子只用于个性化。

## 9. 穷举与测试证据

| 指标 | 实测 |
|---|---|
| checks | 107（passed 107 / failed 0） |
| 代表路径穷举 | 6561 条（每模块 3 条代表路径全组合） |
| 最大屏数 | 14（≤14） |
| 最大追问数 | 6（≤6） |
| 单模块最大追问 | 2（≤2） |
| 最大深度 | 2（≤2） |
| 测试耗时 | 15.65s |
| 复跑 | `python work/product_survey/test_survey.py`（退出码 0） |

## 10. 数据契约速查

- `brief_schema.json`：模块对象 `m1_product/m2_audience/m3_selling_point/m4_materials/m5_activity/m6_live/m7_shooting/m8_other` 为权威结构；派生别名 `activity/materials/duration_pref/style_pref/must/never/limits`。
- 关键状态：`m5_activity.mode=confirmed|draft|undetermined`（决定是否写数字）、`m6_live.status=live|preview|unknown`（决定 CTA）、`m7_shooting.face_mode`（不露脸版）、`m8_other.duration`（15/30/45/60/90）。
- 示例：`examples/brief_full.json`、`brief_minimal.json`、`brief_no_activity.json`、`brief_no_face.json`、`brief_defaults.json`（均由参考引擎生成并通过 schema 校验）。

*branch_rules v1.0.0 · 由 product-survey（task-13）维护。*
