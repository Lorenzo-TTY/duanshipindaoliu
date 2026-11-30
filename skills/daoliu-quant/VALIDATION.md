# VALIDATION.md — 端到端验收与一致性对拍（daoliu-quant v1.0.0；v2 见 `VALIDATION_v2.md`）

> 验收对象：`deliverables/skills/daoliu-quant/`（Agent Skill 包）
> 验收时间：2026-11-06 ｜ 模型：`model_spec v1.0-frozen`（权重 0.80 钩子力 + 0.20 画面说服力，Lead 审定冻结）
> 复现环境：Windows + Python 3.12（numpy/pandas/openpyxl/Pillow 可用；**无需联网**）

## 0. 结论先行

| 验收项 | 结果 | 判定 |
|---|---|---|
| pipeline 端到端（5 个真实样例 43/47/53/31/15） | 全部 exit=0，分数与 modeler `per_video_scores.csv` 一致（Δ≤0.01） | ✅ |
| modeler 对拍（54 条，merged / matrix 两种来源） | max\|Δ\|=**0.03**、mean\|Δ\|=0.0072、Spearman=**1.0**、分档一致率 **100%** | ✅ |
| eval harness（13 cases） | **13/13 PASS**，pass_rate=1.0 ≥ gate 0.9 | ✅ |
| 单元测试 | **39 tests OK**（`python -m unittest discover -s tests -t .`） | ✅ |
| 契约/schema | 输入/特征/评分/建议/报告清单全部过 JSON Schema 校验 | ✅ |
| 品类兼容框架 | 底妆包 active + 模板 draft 均可加载并通过 `category_pack_schema.json` | ✅ |
| 诚实边界 | 中/低档不可分、跨批外推失败、付费混杂 —— 已在报告/文档显式披露 | ✅（非缺陷，是定位） |

## 1. 端到端样例（真实样本，predict vs truth）

运行命令（在 skill 根目录）：
```bash
for fid in 43 47 53 31 15; do
  python scripts/pipeline.py --input assets/examples/example_input_${fid}.json --outdir examples/outputs/${fid}
done
# 退出码：0（5/5）
```

| fid | 批次 | Y（视频引流占比） | 真实档位 | modeler 分/分档 | 本 skill 分/分档 | Δ | 置信度 | 建议数 | 输出 |
|---|---|---:|---|---|---|---:|---|---:|---|
| 43 | E | 42.28% | 高 | 87.05 / S | **87.04 / S** | -0.01 | high | 8 | [examples/outputs/43](examples/outputs/43/report.html) |
| 47 | E | 20.82% | 中 | 62.70 / D | **62.70 / D** | 0.00 | high | 8 | [examples/outputs/47](examples/outputs/47/report.html) |
| 53 | E | 13.68% | 低 | 55.62 / D | **55.62 / D** | 0.00 | high | 8 | [examples/outputs/53](examples/outputs/53/report.html) |
| 31 | D | 49.40% | —（D 批无人工分组） | 74.35 / A | **74.36 / A** | +0.01 | high | 8 | [examples/outputs/31](examples/outputs/31/report.html) |
| 15 | B | 33.80% | —（B 批截图胶囊值） | 82.37 / S | **82.36 / S** | -0.01 | high | 8 | [examples/outputs/15](examples/outputs/15/report.html) |

单条复核：
```bash
python scripts/pipeline.py --input assets/examples/example_input_43.json --outdir /tmp/run_43
# 输出：status=completed, score=87.04, grade=S, confidence high(1.0), advice=8, exit=0
```

## 2. 与 modeler 的一致性对拍（54 条）

运行命令：
```bash
python scripts/check_consistency.py \
  --model-spec ../work/model/modeler/model_spec.json \
  --per-video ../work/model/modeler/per_video_scores.csv \
  --feature-matrix ../work/model/modeler/feature_matrix.csv \
  --text-csv ../work/coding/text/text_features.csv \
  --visual-csv ../work/coding/visual/visual_features_a.csv ../work/coding/visual/visual_features_b.csv \
  --out examples/consistency_report_merged.json
# 退出码：0
```

| 来源 | n | max\|Δ\| | mean\|Δ\| | Spearman | 分档一致率 | 维度 max\|Δ\| | 判定 |
|---|---:|---:|---:|---:|---:|---|---|
| merged（text+visual CSV 合并 + av_* 取自 modeler 矩阵） | 54 | **0.03** | 0.0072 | **1.0** | **100%** | hook 0.05 / visual 0.05 / 其余 ≤0.03 | PASS |
| matrix（直接读 modeler feature_matrix，纯公式校验） | 54 | **0.03** | 0.0072 | **1.0** | **100%** | 同上 | PASS |

原始报告：`examples/consistency_report_merged.json`、`examples/consistency_report_matrix.json`。
公式：`F_j=100×clip((v−min)/(max−min),0,1)`；`D_k=100×Σv_jk·F_jk/Σv_jk`；`Score=100×Σw_k·D_k/Σw_k`（仅 hook 0.8 + visual 0.2）；
`tier: S≥80.3/A≥73.2/B≥67.4/C≥64.7/D<64.7`；缺失规则 neutral/fallback/drop 与 model_spec 一致。

## 3. eval harness（13 cases）

```bash
python evals/run_eval.py --mode pipeline
# 13/13 PASS, pass_rate=1.0 ≥ gate 0.9；退出码 0
```
覆盖：4 正例（完整/真实样例回归/--model-spec）、3 反例（文案过短/非底妆品类/双侧缺失 → 拒绝）、
4 边界（仅文本降级/仅画面降级/合成帧 auto_only/纯文本 47）、2 样例回算（47/31 与 modeler 一致）。
触发集：`evals/trigger_queries.json`（20 条：10 正/10 近义负样本）+ `--mode trigger` 统计骨架
（需 agent 实跑回填 `trigger_results.json`；当前状态 pending_agent_run，未计入本次机器验收）。

## 4. 单元测试

```bash
python -m unittest discover -s tests -t .
# Ran 39 tests ... OK（退出码 0）
```
覆盖：YAML/JSON Schema 校验、品类包加载与语义校验、registry↔scorecard 引用完整性、文本 golden 3 条、
画面自动指标（合成帧）、评分引擎（43 期望 87.05±0.2 / 单调性 / 降级 coverage / 阈值）、建议非空与 schema、
报告生成（Markdown/HTML/manifest）、pipeline 端到端（真实样例 exit0 / 非底妆 exit2 / 纯文本 exit3）。

## 5. 诚实边界（必须随报告披露）

1. **中/低档不可分**：E 批三档精确一致 58.3%、相邻 83.3%；47（中，62.7）与 53（低，55.62）都落 D；
   分档阈值 B/C=67.4 可靠性低。对外只说“可解释排序/诊断”，不承诺“预测你这条是 S/A/B”。
2. **跨批外推失败**：D4 ρ=0、D4+B15 ρ=−0.30；B15 被打到 S（82.36）但真实 Y=33.8%（中位）。
   模型只在 **E 批同口径（平台“视频XX%”）+ 底妆 + 付费占比≤35%** 的场次内有效。
3. **未观测投放混杂**：E 批付费占比与视频占比样本内 r≈+0.77；控制付费占比后钩子 ρ 从 +0.70 降到 +0.41(ns)。
   高视频占比可能部分是买来的流量，内容贡献会被高估；报告必须展示 `paid_ratio` 与披露。
4. **小样本**：L1 n=17；L1 ρ=0.536（95%CI [−0.18,0.86]）、E ρ=0.663（CI[−0.26,0.97]）——显著但区间宽。
5. **尚未完成**：trigger eval 的 with/without skill 实跑（骨架已就绪）；真实投放 A/B 实验（不在本交付范围）。

## 6. 复现清单（全部退出码 0）

```bash
cd deliverables/skills/daoliu-quant
python scripts/validate_input.py --input assets/examples/example_input_43.json          # 0
python scripts/pipeline.py --input assets/examples/example_input_43.json --outdir /tmp/r43  # 0
python scripts/check_consistency.py --model-spec ../work/model/modeler/model_spec.json \
  --per-video ../work/model/modeler/per_video_scores.csv \
  --feature-matrix ../work/model/modeler/feature_matrix.csv \
  --text-csv ../work/coding/text/text_features.csv \
  --visual-csv ../work/coding/visual/visual_features_a.csv ../work/coding/visual/visual_features_b.csv  # 0
python -m unittest discover -s tests -t .                                               # 0
python evals/run_eval.py --mode pipeline                                                # 0
python evals/run_eval.py --mode trigger --init                                          # 0（生成结果模板）
```
