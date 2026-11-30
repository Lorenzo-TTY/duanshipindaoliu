# 品类扩展指南（category extension guide）· daoliu-quant

> **核心承诺**：新增品类 = **写一份 YAML 配置 + 标定样本 + 验收**，不改 `scripts/` 一行代码。
> 本文是给交付工程师/甲方运营的六步协议；每步都有产出物和验收门。

```
采集要求 → 口径核验 → 特征映射 → 权重先验 → 校准协议 → 验收标准
   │          │          │          │          │          │
 字段清单    Y 语义      pack 特征   维度/特征   LOOCV      eval 通过
 样本规模    批次证据    白名单/扩展  权重先验    三档校验    status=active
```

## 0. 什么时候需要新品类包

- 输入 `category.category_id` 不在任何 active pack 的 `applicability.required_category_values` 中。
- 现有 pack 的品类定义/权重/话术明显不适配（如唇妆的“色号/显色/沾杯”与底妆的“持妆/服帖/遮瑕”决策链不同）。
- 同一大类下差异很大的子品类（如“底妆-遮瑕”vs“底妆-定妆散粉”）可先共用底妆 pack，若校准后方向冲突再拆分。

**不要**为了一个样本新建 pack；至少 20-30 条标定样本（有金标 Y 的优先）。

## 1. 采集要求（Data requirements）

产出：`data_contract.required_inputs` + 采样清单。

| 项 | 要求 | 说明 |
|---|---|---|
| 样本量 | ≥20 条（有 Y 的 ≥12 条理想；L1 越高越好） | 小样本只做排序/分档，不做点预测 |
| Y 口径 | 与底妆一致：短视频引流占比（视频XX%） | 若平台有更直接的“引流直播间次数”优先用，并写清定义 |
| 内容素材 | 每条：口播文案时间轴（≥15 字有效文本）+ 关键帧（6 帧起，或 1-3s/帧） | 缺一则降级，不能算完整标定 |
| 上下文 | 直播日期/账号/场次观看/付费占比/价格带 | 混杂变量与规模 context |
| 代表性 | 覆盖高/中/低三档；覆盖不同账号类型/价格带 | 避免只采高占比样本（选择偏差） |
| 隐私/合规 | 不采集个人信息；素材授权明确 | 交付包只放特征与文案，不放原视频 |

产出检查：`python scripts/validate_input.py --input <样本>.json` 对每条样本返回 accept（完整模态）。

## 2. 口径核验（Metric verification）

产出：`data_contract.target_metric` + `data_contract.data_quality_rules` + 口径证据（截图/导出字段对照表）。

1. 确认平台原字段名与定义：`短视频引流占比`（视频XX%）≠ `穿透率` ≠ `付费占比/feed 占比`。
2. 逐条核对：截图/导出 → Y 列；记录不一致样本与处理（修正/剔除/降级）。
3. 批次差异：不同采集批次/时间/账号的 Y 分布可能不同 → 同构念内批次内 rank/z，禁止跨口径混算。
4. 混杂披露：付费占比、场次规模、账号体量；至少做“控制付费占比后的敏感性”。
5. 写进 pack 的 `data_contract.batch_notes` 与 `benchmarks.paid_ratio_warning`。

**红线**：口径没核清的字段不得进 Y（参考底妆：B 批 13-24 全批不可用、D 批 35-42 不可用）。宁可样本少，不可口径混。

## 3. 特征映射（Feature mapping）

产出：`feature_mapping`（enabled_dimensions / dimension_weights / feature_weights_override / feature_extensions /
text_lexicon_extend / visual_checks_extend）。

1. **复用优先**：72 个通用特征先映射；只有“本品类决策链独有”的才扩展。
2. **扩展特征**：id 必须以 `<category_id>_` 前缀（如 `lip_`），在 `feature_mapping.feature_extensions` 声明
   （id/name/type/enum/min/max/description），并在 `scripts` 侧只需注册表（脚本不写 if 品类）。
3. **词典扩展**：`text_lexicon_extend`（product_names/ingredient_tech/shade_or_fit/pain_point 等）追加品类词；
   规则法抽取会自动合并，无需改代码。
4. **画面检查扩展**：`visual_checks_extend` 声明本品类最关键的视觉证据（如唇妆的“上唇试色/沾杯测试”）。
5. **权重覆盖**：`feature_weights_override` 只覆盖特征权重（维度内自动归一化），不删特征。
6. 产出后跑：`python scripts/score.py --features <标定样本特征> --category-pack <新pack>` 验证能正常加载。

示例（唇妆草图，仅示意）：
```yaml
feature_mapping:
  enabled_dimensions: [D1_hook, D2_proof, D3_mechanism, D4_cta, D5_visual, D6_structure]
  dimension_weights: {D1_hook: 0.22, D2_proof: 0.20, D3_mechanism: 0.18, D4_cta: 0.18, D5_visual: 0.12, D6_structure: 0.10}
  text_lexicon_extend:
    shade_or_fit: [黄皮, 冷皮, 橄榄皮, 豆沙色, 枫叶红, 显白, 不显唇纹]
    pain_point: [沾杯, 拔干, 显唇纹, 涂不匀, 掉色]
  visual_checks_extend:
    - {id: 上唇试色, description: 不同光线下真人上唇试色, rubric_feature: demo_presence, weight_hint: high}
    - {id: 沾杯测试, description: 喝水/纸巾沾杯测试, rubric_feature: demo_type, weight_hint: high}
```

## 4. 权重先验（Weight priors）

产出：`weight_priors`（source/rationale/status/todo/expected_signs）。

1. 先写**先验**：品类决策链（用户先看什么→再确认什么→最后被什么推动）+ 报告/类目知识；不要写“拟合结果”除非真做过。
2. 维度权重之和必须 = 1.0（加载时校验）；特征权重覆盖后维度内自动归一化。
3. `expected_signs` 记录每个特征预期方向（+/-），校准后核对方向是否一致；不一致要写原因。
4. `status`: `placeholder`（未校准）→ `draft`（有先验）→ `calibrated`（过验收）。
5. 校准后把“先验 vs 拟合”的差异写进 `weight_priors.rationale`，便于甲方追问。

## 5. 校准协议（Calibration protocol）

产出：`calibration`（protocol/reference_samples/n/status/acceptance）。

1. **样本分层**：L1（口径已核）主拟合；L2 弱标签只做一致性检验；L3 不进拟合。
2. **方法**：稀疏非负评分卡（≤7 维），LOOCV；与 ridge/ordinal 对照；方向与先验冲突时保守。
3. **分档阈值**：用人工三档（高/中/低）+ 预测分数画 ROC/混淆矩阵，选三档准确率最大且可分的阈值，
   bootstrap 给区间；阈值写入 `grade_thresholds`。
4. **稳定性**：bootstrap 重采样权重区间；留批外推（如留 E 批）；报告“哪一折最差”。
5. **敏感性**：控制付费占比/场次规模后主特征是否仍显著；纳入 L2 后结论是否稳定。
6. **产物**：`calibration.status_note` + 项目内 `VALIDATION.md`（回测数字/CI/失效条件）。
7. **替换方式**：更新 pack 的 `weight_priors`/`grade_thresholds`（无需改代码）；
   若模型形态变化较大，也可用 `--model-spec` 传入完整 scorecard。

验收门槛（写在 `calibration.acceptance`）：
```yaml
acceptance:
  loocv_spearman_min: 0.5
  e_batch_three_grade_accuracy_min: 0.7   # 换成该品类的三档校验集
  direction_consistency_min: 0.8
  report_interval: "必须报告 bootstrap 置信区间；小样本不给点预测精度承诺"
```

## 6. 验收标准（Acceptance）

产出：pack `status: active` + eval case + 回归记录。

- [ ] `config/category_pack_schema.json` 校验通过（`load_category_pack` 自动执行）。
- [ ] 维度权重和=1；扩展特征前缀正确且不与主注册表冲突；override 只引用已注册特征。
- [ ] 标定样本端到端跑通（accept/degrade 合理，无崩溃）。
- [ ] 回测达标（§5 门槛）；报告写明 CI 与失效条件。
- [ ] 新增/更新 `evals/evals.json`：至少 1 个正例 + 1 个边界（缺模态）+ 1 个品类反例（用错 pack 应拒绝）。
- [ ] 更新 `config/categories/_template.yaml` 若发现新的通用字段需求。
- [ ] 更新 README/SKILL.md 的“支持品类”列表与 CHANGELOG。
- [ ] `python -m unittest discover -s tests -v` 与 `python evals/run_eval.py --mode pipeline` 全绿。

## 7. 常见坑

| 坑 | 表现 | 处理 |
|---|---|---|
| 口径混用 | Y 分布与底妆差异巨大/语义解释不通 | 回到 §2 核字段，不迁就 |
| 选择偏差 | 样本全是高占比场次 | 补中/低档样本，或声明只在高档内排序 |
| 词典不足 | 规则法漏掉品类专有词 | `text_lexicon_extend` 补词，不改脚本 |
| 权重和不为 1 | 加载报 `PACK_INVALID` | 调整 `dimension_weights` |
| 扩展特征没前缀 | 加载报 `PACK_INVALID` | 改成 `<category_id>_xxx` |
| 只改 Y 不改阈值 | 三档准确率低 | 按 §5 重新校准 `grade_thresholds` |
| 非底妆输入被 fallback 硬算 | 报告结论失真 | 保持 `fallback_policy.on_category_mismatch: refuse`，除非明确接受降级 |

## 8. 文件与命令速查

```bash
# 复制模板
cp config/categories/_template.yaml config/categories/lip_makeup.v1.yaml
# 编辑后校验（加载会自动按 category_pack_schema.json + 语义规则校验）
python scripts/score.py --features /tmp/fv.json --category-pack config/categories/lip_makeup.v1.yaml
# 批量抽取/评分（套用同一 pipeline，仅换 pack）
python scripts/pipeline.py --input sample.json --outdir out --category-pack config/categories/lip_makeup.v1.yaml
```
