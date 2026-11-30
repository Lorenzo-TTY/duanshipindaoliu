# 模型方法论与边界（model method）· daoliu-quant v1.0

> 面向评审/甲方/维护者：模型是什么、为什么这样设计、分数怎么来、实际验证到什么程度。
> 唯一权威配置 = `work/model/modeler/model_spec.json`（v1.0，2026-11-06 冻结点版本），本文件是其人类可读说明。
> 本文件与 `config/scorecard.json`、`scripts/score.py`、`scripts/check_consistency.py` 三者必须一致。

## 1. 任务定义

- **输入**：单条导流短视频的内容侧信息（口播文案时间轴、关键帧语义/自动指标）+ 品类 + 客户上下文。
- **输出**：① 内容导流力评分（0-100，同口径内相对排序）+ 分档 S/A/B/C/D；② 分阶段优化建议；③ 可审计报告。
- **目标变量 Y**：短视频引流占比（平台“视频XX%”胶囊），代表内容对直播间流量结构的贡献。
- **不做什么**：不预测 GMV/ROI/成交、不做点预测、不评价直播间承接（主播/场控/货盘）、不做纯流量分析。

## 2. 为什么用“固定权重可解释评分卡”

1. L1 高置信只有 n=17：任何树模型/NN 都会过拟合；评分卡 0 个自由参数，可复现、可审计、可解释。
2. 报告需要逐特征给出证据（口播原句/帧路径），评分卡天然支持“拆解→建议”。
3. 防过拟合靠制度：非负权重、维度少、LOOCV + 留批外推 + bootstrap 稳定性 + E 批三档校验；
   不通过证据门槛的维度**不进总分**（只诊断），而不是硬拟合。
4. 已知混杂（投放、场次规模、口径混用）通过“披露 + 拒答/降级”处理，不能靠模型拟合掉。

## 3. 维度与权重（v1.0 冻结）

| 维度 | 名称 | 进总分权重 | 角色 | 证据等级 | 说明 |
|---|---|---:|---|---|---|
| hook | 钩子力 | **0.80** | 计分 | A_strong | L1 ρ=+0.52(p=.039)、E ρ=+0.70(p=.012)、IORE 同账号 ρ=+0.78(p=.048)；与付费占比正相关(ρ=+0.63)，部分效应可能由投放/场次驱动 |
| visual | 画面说服力 | **0.20** | 计分 | B_moderate | 方向全正但无一显著（L1 ρ=+0.29、E ρ=+0.39），仅作次权重 |
| pain | 痛点人群匹配 | 0 | 诊断 | D_contradictory | L1 ρ=-0.19、E ρ=-0.45：方向与理论相反，不进总分 |
| proof | 价值证明力 | 0 | 诊断 | D_contradictory | L1 ρ≈0、E ρ=-0.33；高分组证明力并不更高 |
| mech | 转化机制力 | 0 | 诊断 | D_contradictory | E +0.24(ns) 但 IORE 内 -0.39：方向不一致 |
| cta | 进房引导力 | 0 | 诊断 | D_contradictory | L1 -0.18、E -0.19、IORE -0.25：方向为负，**产品规则绝不写“CTA 越弱越好”** |
| struct | 结构效率 | 0 | 诊断 | D_contradictory | L1 -0.43(p=.087)、IORE -0.88(p=.017)：高度疑似编码/场次混杂 |
| coupling | 图文一致性 | 0 | 仅增量检验 | increment_test_only | 方向不一致，只做 Δ 检验 |

**一句话**：本模型实际是一个“**钩子力(80%) + 画面说服力(20%)**”的可解释排序器；其余 5 维照常算分用于诊断与建议，
但不得进入总分（加入会稀释并产生反常识结论）。禁止实现任何负向规则。

## 4. 分数怎么算（`score.py` 与 model_spec 逐项一致）

```
F_j   = 100 × clip((v_j − min_j) / (max_j − min_j), 0, 1)          # rubric 锚点（0-100）
缺失：neutral → F=50 且计入可用；fallback → 用自动画面代理（av_*）；drop → 不可用
D_k   = 100 × Σ_j v_jk × F_jk / Σ_j v_jk                          # 维度内加权均值（仅可用特征，含 neutral）
Score = 100 × Σ_{k∈total} w_k × D_k / Σ_{k∈total} w_k             # total={hook .8, visual .2}
tier  = S≥80.3 / A≥73.2 / B≥67.4 / C≥64.7 / D<64.7                # E 批 12 条人工三档一次性校准
coverage = 可用计分维度权重和；confidence = coverage≥0.99 high / ≥0.8 medium / else low
```

- 维度可用特征 <2 → 维度缺失；总分在可用计分维度上重新归一化（coverage = 可用权重和）。
- 钩子力 3 特征：`t_hook_strength`(0.45) + `t_hook_type` 先验(0.30) + `v_first3s_visual` 先验(0.25)；
  画面 3 特征：`v_product_visibility`(0.35) + `v_face_frame_ratio`(0.25) + `v_visual_quality_score`(0.40)。
- `hook_type` / `first3s_visual` 先验映射见 `config/scorecard.json.categorical_encodings`；
  自动代理公式见 `config/visual_auto_norms.json.auto_proxy` 与 model_spec（0.5×cut_rate_0_3 + 0.3×colorfulness_0_3 + 0.2×mean_abs_diff_0_3 等）。

## 5. 验证结果（v1.0，诚实版）

| 验证 | 结果 | 解读 |
|---|---|---|
| L1（n=17）Spearman | **ρ=0.536，p=0.030**；cluster bootstrap 95%CI=[−0.18, 0.86] | 显著但区间很宽，含 0；属小样本排序器 |
| E 批（n=12）Spearman | **ρ=0.663，p=0.019**；CI=[−0.26, 0.97] | 与金标同向；控制付费占比后 ρ=0.41(ns) |
| E 批三档 | 精确 58.3%，相邻 83.3%，pairwise 高>中 79.2% | 高组可分；**中/低档不可分**（见 per_video_scores） |
| 跨批外推 | D4 ρ=0；D4+B15 ρ=**−0.30（未通过）** | B15 被打到第 89 百分位但实际 Y=33.8%：**只适用 E 批同口径** |
| A 弱标签 | ρ=0.27（ns） | 方向弱正，不支持 A 批口径=视频占比 |
| C 弱标签 | ρ=−0.80（ns） | 方向不一致，不进主拟合 |
| 分档阈值可靠性 | A/B=73.2、D=64.7 较可靠；B/C=67.4 可靠性低 | 报告中必须注明“中/低档区分力弱” |
| 与 modeler 对拍 | 54 条 max|Δ|=**0.03**、mean|Δ|=0.007、ρ=**1.0**、分档一致率 **100%** | `check_consistency.py` 复算，PASS |

## 6. 复现与更新

```bash
python scripts/check_consistency.py \
  --model-spec ../work/model/modeler/model_spec.json \
  --per-video ../work/model/modeler/per_video_scores.csv \
  --feature-matrix ../work/model/modeler/feature_matrix.csv \
  --text-csv ../work/coding/text/text_features.csv \
  --visual-csv ../work/coding/visual/visual_features_a.csv ../work/coding/visual/visual_features_b.csv
# 期望：max|Δ|≤0.5 且 Spearman≥0.99（当前 0.03 / 1.0）
```

- 模型版本：`config/scorecard.json.model_version = "1.0"`；`calibration_status=provisional`（验证证据有限，不对外承诺点预测）。
- 任何权重/阈值/规则变更 → 重跑 `check_consistency.py` + `tests/` + `evals/`，更新本文件与 CHANGELOG；回归只升不降。
- `--model-spec` 可覆盖（完整 scorecard / 增量权重阈值），阶段2 之后的迭代无需改脚本。

## 7. 已知失效条件

- 样本选择偏差：L1 中 D/B 的 5 条是“视频为最大来源”的子集（49%–56%/33.8%），属条件分布，外推到低占比区间未经验证。
- 未观测投放：付费占比与视频占比样本内 r≈+0.77；控制后钩子 ρ 降到 0.41(ns)，内容贡献可能被高估。
- 口径混用：B 批穿透率、D 35–42 付费/feed 占比不是 Y；输入若含此类数值只作协变量。
- ASR 质量：错别字/漏句会低估钩子与机制；规则法抽取决不能替代人工复核。
- 小样本：n=17，只做排序/分档，不给点预测精度；中/低档不可分。
- 跨品类/跨平台：底妆权重不适用唇妆/护肤；其他平台无同名 Y，不能直接迁移。
- 画面语义缺失（auto_only）：D5 只能靠自动指标，钩子维度用 av_ 代理，置信度低、必须标注。
