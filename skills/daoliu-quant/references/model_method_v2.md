# 多因子导流效果模型（model_method_v2）· daoliu-quant v2

> Round2 核心变化：从“2 维内容导流力评分卡（v1）”升级为“**先分类 → 多因子加权 DEI**”。
> 框架来源：`work/rubrics/round2_multi_factor_framework.md` §二-三；权重配置：`config/weights/*.yaml` + `config/archetypes.yaml`。
> 状态：**2.0-placeholder（接口冻结，先验权重）**；`work/model/round2/model_spec_v2.json` 到位后替换权重/阈值并冻结为 2.0-frozen。
> v1（model_spec v1.0-frozen）保留：`score.py` 默认 engine=v1（0.80×钩子力+0.20×画面说服力），`--engine v2` 走多因子。

## 1. 为什么需要多因子

- 单指标（短视频引流占比 I1）不能覆盖“效率/规模/承接/流量能力”：**I1 与穿透率 I2 构念相反**（E 批 r≈−0.83），
  简单相加会把“大场稀释”误读为“导流差”。
- 用户诉求：导流效果要体现为一组带权重的因子（含“隐形/低权重”项），且**不同内容类别权重不同、框架统一**。
- 模型形态选择：formative index（构成性指标）+ 分层权重（指标层/维度层/类别层），小样本下比因子分析/复杂模型更稳、可解释。

## 2. 指标池与效果维度（可观测）

| 维度 | 指标 | 口径 | 覆盖 n | 方向 |
|---|---|---|---|---|
| D-A 导流份额（0.40） | I1 短视频引流占比；I9 自然流量占比（1−付费占比） | 平台“视频XX%”；份额含金量调节 | 17；12 | + |
| D-B 引流效率（0.25） | I2 平台穿透率；I3 曝光进房效率 | 观看/曝光；引流观看/视频曝光 proxy | 36；8 | + |
| D-C 规模与承接（0.25） | I4 引流观看人次(log)；I5 承接质量；I6 成交效率 | 观看×份额；停留/转粉/互动；转化率 | 17；24；24 | + |
| D-D 流量能力（0.10） | I7 视频曝光量(log)；I8 视频引导销量增量 | 曝光能力（非导流 Y）；弱指标 | 54；12 | + |

> I2 与 I1 的张力是显式建模的：D-A 与 D-B 分开，权重不同；DEI 中不做“相加后当同一构念”的解释。

## 3. 三层权重（全部配置化，代码不写死）

1. **指标层**（`indicator_weights.yaml`）：维度内 I 指标权重 = 熵权-CRITIC（客观，覆盖≥8 时计算）+ AHP 先验，5:5 混合；
   共同覆盖<8 → 100% AHP。当前 `weight_objective: null`（占位），`TODO(model_spec_v2)` 用 modeler `indicator_table.csv` 的客观权重替换。
2. **维度层**（`dimension_weights.yaml`）：`global_prior = 0.40/0.25/0.25/0.10`；证据校准用 empirical Bayes 向先验收缩（n 小钉住先验）；
   当维度无实测指标时用 `content_proxy`（内容因子 → 维度）代理，实测/代理 7:3 融合。
3. **类别层**（`class_weights.yaml`）：`W_{d|k} = softmax(log(prior_d) + Δ_{k,d} + intent_modifier)`；Δ 先验（K1 机制↑/K2 证明↑/K3 结构↑/K4 钩子↑/K6 画面↑），上限 ±0.15。

## 4. 计算流程（`score_v2_engine.py`，与 `score.py --engine v2` 一致）

```
内容特征（54 条编码）→ 5 内容因子 F1-F5（0-100，配置加权）
输入上下文/指标（I1-I9，可选）→ 指标子分（配置归一化）→ 维度实测分
Z_d = measured / proxy / 7:3 blend / missing          # 4 个效果维度 0-100
W_d = softmax(log(prior_d) + Δ_k + intent_mod)        # 类别条件化维度权重
DEI = 100 × Σ W_d·Z_d / Σ W_d                          # 仅可用维度归一化（coverage）
tier: S≥80 / A≥70 / B≥60 / C≥50 / D<50                # 占位阈值（TODO 校准）
敏感性：每个可用维度权重 ±20% 网格 → DEI 区间与最大偏移
置信度：coverage × 代理惩罚（全代理 ×0.65）× 缺失维度惩罚（每维 −0.08）
```

**没有实测指标时**（预测新视频的常态）：DEI 由内容因子代理构成，输出 `DEI_PROXY_ONLY` 并只解释为「内容导流潜力」；
有实测（场次已发生、有截图/平台导出）时：按 7:3 融合并标注 `source`。

## 5. 验证与当前证据

| 项目 | 状态/结果 |
|---|---|
| 指标覆盖 | I1 n=17、I2 n=36、I4 n=17、I5/I6 n=24、I7 n=54、I9 n=12（`work/model/round2/coverage_report.md`） |
| 权重来源 | 指标层 AHP 先验（配置）；客观熵权-CRITIC 待 modeler indicator 表替换（TODO） |
| 维度权重校准 | empirical Bayes 占位（无 calibrated 值）；TODO model_spec_v2 |
| DEI 回测 | **未完成**（modeler 正在产出 model_spec_v2 / DEI 对拍）；当前 DEI 不得对外宣称已校准 |
| 类别权重 | 理论先验（Round2 §3.2），类内样本小，待方向校验 |
| v1 侧已验证 | 54 条 max|Δ|=0.03、ρ=1.0、tier 100%（见 `VALIDATION.md`）；v2 未改变 v1 路径 |
| 敏感性 | 单样例 ±20% 权重扰动 DEI 区间（如 43：68.37–70.51），report 展示 |

## 6. 诚实边界

- **DEI 不是成交/ROI 预测**，也不是唯一验证目标；验证以可观测指标（I1/I2/I5/I6）为准。
- 2.0 权重为**占位先验**：`DEI_PLACEHOLDER_WEIGHTS` flag 必须在报告/对外材料中披露，不得宣称“已校准”。
- 指标覆盖不均、混用实测与代理时必须标注 source；跨批次外推未通过（v1 已证，v2 继承该限制）。
- 类别判定为规则法（非人工金标）；类内权重以先验为主，K3-K6 样本少。
- Round1 结论仍有效：钩子是唯一稳健内容信号；CTA/证明/结构在本样本方向反常，只作诊断。

## 7. 更新协议（model_spec_v2 到位后）

1. 读 `work/model/round2/model_spec_v2.json`：替换 `config/weights/indicator_weights.yaml`（客观权重/归一化）、
   `dimension_weights.yaml`（calibrated 维度权重）、`class_weights.yaml`（类内 Δ 方向校正）、`scorecard_v2.json`（阈值/状态）。
2. 跑 DEI 对拍（modeler 的 `indicator_scores.csv` / DEI）：要求排序一致（Spearman≥0.99）或 max|Δ|≤0.5；
   新增 `tests`/`evals` 对拍 case。
3. 状态改 `2.0-frozen`，更新 `VALIDATION_v2.md` 与本文 §5；重跑 51+ tests 与 18 evals，回归只升不降。
4. 若类内 Spearman 方向不符：Δ 收缩并标“待验证”，不硬拟合。
