# VALIDATION_v2.md — Round2 能力验收（daoliu-quant **v2.0.0-frozen**）

> 验收对象：`deliverables/skills/daoliu-quant/` 的 v2 三项新增能力（拆解视频 / 先分类 / 多因子 DEI）+ v1 回归。
> 时间：2026-11-06 ｜ 模型：v2 = `2.0.0-frozen`（`work/model/round2/model_spec_v2.json`，Lead 冻结；DEI 对拍 PASS），v1 = `1.0-frozen` 保留。
> 环境：Windows + **Python 3.12（bundled：`C:\Users\TT\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`，含 Pillow/numpy）**；ffmpeg 4.3.1；无网络依赖。

## 0. 结论先行（冻结口径）

| 验收项 | 结果 | 判定 |
|---|---|---|
| 视频拆解（真实 mp4：43 / 31） | 43：34 帧 / 12 镜头 / 6 分段（四阶段齐）；31：29 帧 / 15 镜头 / 5 分段；均产出 decomposition.json + 语义模板 | ✅ |
| 先分类 v2（taxonomy_v2_spec） | 54 条 replay：primary **54/54**、intent family **54/54**；K1/K2 双标签、A 一票判、B1/B2、UNKNOWN 齐全 | ✅ |
| 多因子 DEI（5 真实样例，冻结权重） | 43 **55.81/A**、47 **51.62/B**、53 **47.23/B**、31 **70.25/S**、15 **60.78/A**（详见 §3） | ✅ |
| DEI 对拍（modeler frozen CSV） | valid n=35/54；Z max\|Δ\|=0.0053；W max\|Δ\|=0；DEI max\|Δ\|=0.0063；Spearman=1.0；tier_match=100% | ✅ |
| eval（18 cases：v1 13 + v2 5） | **18/18 PASS**（pass_rate=1.0） | ✅ |
| 单元测试 | **48 tests OK**（v1 39 不回归 + v2 9） | ✅ |
| v1 回归 | pipeline 默认 engine=v1：43=87.04/S、47=62.70/D、53=55.62/D、31=74.36/A、15=82.36/S（与 modeler 一致） | ✅ |
| 包体积 | 清理后 **198 files / ≈2.00MB**（<5MB，无 >1MB） | ✅ |

## 1. 视频拆解（decompose_video.py，真实 mp4 最小链路）

工作目录 = skill 根目录（`deliverables/skills/daoliu-quant`）；数据在项目 `data/`：

```bash
# 43（33.7s，E 批）
python scripts/decompose_video.py --video ../../../data/43/视频.mp4 --transcript ../../../data/43/时间轴文案.txt --outdir /tmp/dl43 --video-id 43
# 31（29.05s，D 批）
python scripts/decompose_video.py --video ../../../data/31/31.mp4 --transcript ../../../data/31/31.txt --outdir /tmp/dl31 --video-id 31
```

| 视频 | 时长 | 抽帧 | 镜头（方法） | 四阶段分段 | 输出 |
|---|---:|---:|---|---:|---|
| 43 | 33.7s | 34 | 12（ffmpeg_scene） | 6（S1/S3/S2/S4） | decomposition.json + semantic_coding_template.json |
| 31 | 29.05s | 29 | 15（ffmpeg_scene） | 5 | 同上 |

- `decomposition.json`：`shots[]`（start/end/keyframe/stats）、`segments[]`（stage）、`stage_timeline`、`stage_stats`、`visual_stats.overall/per_shot`、`keyframes[]`。
- 场景检测：`select='gt(scene,TH)' + showinfo` 解析 pts_time；无结果自动回退帧差法（合成静态视频验证 fallback）。
- 无文案时 `no_transcript=true`、segments 为空；语义特征由 agent 按 `semantic_coding_template.json` 填表。
- 无 ffmpeg 环境：`FFMPEG_NOT_FOUND` + `--ffmpeg` / `FFMPEG_PATH` / `config/video_decompose.yaml` 自纠。
- 视频一等入口：`python scripts/pipeline.py --video ../../../data/43/视频.mp4 --transcript ... --outdir /tmp/run43`（自动 decompose → 特征 → 评分）。

## 2. 先分类（classify_video.py，taxonomy_v2_spec）

```bash
python scripts/classify_video.py --features /tmp/run43_v2/04_feature_vector.json --out /tmp/classify43.json
```

- 轴1（Gate 准入，优先级 K6>K3>K1>K5>K4>K2）：K1 利益机制 / K2 效果证明 / K3 教程演示 / K4 叙事情绪 / K5 真人种草 / K6 无口播纯画面 / **UNKNOWN**；K1/K2 双强（mech≥2 & proof≥2）输出 `mixed=1 + primary+secondary+label_weights`（0.7/0.3）。
- 轴2（严格优先级）：A 强进房（`cta_live_instruction==1` 一票判）/ C 无导流意图 / B1 挂车 / B2 搜索橱窗 / **UNKNOWN**（CTA 缺失不得默认 C）；B1/B2 legacy 代理为 provisional。
- 输出 schema v2：`archetype{primary,secondary,mixed,label_weights,confidence,status,scores,gate_hits,evidence,missing_fields}` + `intent{primary,family,confidence,status,conflict}` + `flags{is_live_slice,is_ai_generated,needs_human_review}` + `quality{missing_field_count,classification_version,config_hash}`；同时保留 `class/intent` 旧别名供 v1 消费方。
- 54 条 replay fixture：`evals/files/classify_features_54.csv` 对照 `evals/classify_golden.json` → **primary 54/54、family 54/54**；K6 19/21 意图 UNKNOWN；双标签按 K1/K2 Gate 优先级。
- 真实样例：43 K1×B1（mixed K2）｜47 K2×A｜53 K5×A｜31 K2×A｜15 K1×A。
- **诚实声明**：golden 为规则回放值（可审计），不是人工金标；双人盲标 κ / acceptance S2-S5 的 37 条人工 gold 待补（低置信率与 K1/K2 边界准确率届时以人工 gold 报告）。

## 3. 多因子 DEI（score.py --engine v2，冻结权重）

```bash
python scripts/pipeline.py --engine v2 --input assets/examples/example_input_43.json --outdir examples/outputs_v2/43
# 输出：07_classify.json / 08_score_v2.json / 09_advice_v2.json / report.md / report.html / manifest / pipeline_log.json
```

| fid | 类别×意图 | D-A 份额 | D-B 效率 | D-C 规模承接 | D-D 流量能力 | **DEI** | 分档 | ±20% 区间 | 建议 |
|---|---|---:|---:|---:|---:|---:|---|---:|
| 43 | K1×B1（mixed K2） | 71.20 | 40.53 | 42.34 | 64.06 | **55.81** | A | [54.47, 56.96] | 5 |
| 47 | K2×A | 51.85 | 83.13 | 29.41 | 31.62 | **51.62** | B | [50.01, 53.07] | 5 |
| 53 | K5×A | 35.96 | 54.91 | 53.69 | 53.63 | **47.23** | B | [46.43, 48.16] | 6 |
| 31 | K2×A | 77.06 | 72.95 | 63.72 | 50.62 | **70.25** | S | [69.69, 70.73] | 4 |
| 15 | K1×A | 62.96 | 32.71 | 69.59 | 86.56 | **60.78** | A | [59.75, 61.90] | 5 |

- 冻结公式：`Z_d = Σ w_{d,j}·P(I_j)`（P=全局百分位，缺失按可用权重归一；I5/I6 批内百分位）；`DEI = Σ W_d·Z_d / Σ可用W_d`；
  `W` = `class_weight_matrix` 18 行直接查表（K1/K2 data_direction_check、K3-K6 prior_only_uncalibrated），双标签 0.7·primary+0.3·secondary 后投影 `|w−W_global|≤0.15` 归一化。
- 指标层冻结：I1 .832/I9 .168；I2 .314/I3 .686；I4 .451/I5 .242/I6 .242/I8 .065；I7 1.0。维度层：share .4025/efficiency .2670/scale .2209/traffic .1096。
- 分档（参考分布百分位，valid n=35）：S≥67.04 / A≥54.90 / B≥46.02 / C≥38.52 / D<38.52。
- 覆盖双口径：`DEI.coverage`（全局主权重，有效性门槛≥0.75）vs `DEI.class_coverage`（类内，另记）。
- 指标来源：样例带 modeler `P_I*` 子分（`assets/examples` 内 `indicator_scores` 字段，仅样例演示）；无实测指标时自动回退 v1（`FALLBACK_TO_V1` + `CONTENT_WEAK_PREDICTION`）。
- 类内建议：`09_advice_v2.json`（类别×意图×维度缺口 → P0/P1 + 改写示例）；报告含类别卡（双标签/权重）、多因子雷达、指标条、类内权重、敏感性。
- 样例 `08_score_v2.json` 的 `calibration_status=provisional` 指**指标输入为样例演示值**（P_I* 预填），不代表模型权重未冻结；权重/阈值以 `scorecard_v2.model_version=2.0.0-frozen` 为准。

## 4. eval harness（18 cases）

```bash
python evals/run_eval.py --mode pipeline
# 18/18 PASS, pass_rate=1.0 ≥ gate 0.9；退出码 0
```
v2 case：E14（43 K1×B1 + DEI 区间 + 输出齐全）、E15（47 K2×A）、E16（53 K5×A）、E17（31 K2×A）、E18（15 K1×A）；
断言含 class_equals、DEI 区间、engine=multi_factor_v2、v2 产物文件、CALIBRATION_FROZEN flag（v1 case 保留 CALIBRATION_PROVISIONAL）。

## 5. 单元测试（48）

```bash
python -m unittest discover -s tests -t .
# Ran 48 tests ... OK（退出码 0）
```
- v1：39 tests 不回归（schema/抽取 golden/评分/建议/报告/pipeline）。
- v2 新增 9：54 条分类 replay、双标签/K6 UNKNOWN、DEI 结构/敏感性/K6 insufficient、v1 引擎兼容、视频拆解 + `pipeline --video` 视频入口。

## 6. v1 回归（不变）

- pipeline 默认 `engine=v1`：43=87.04/S、47=62.70/D、53=55.62/D、31=74.36/A、15=82.36/S（Δ≤0.01 vs modeler）。
- `scripts/check_consistency.py` 54 条对拍：max|Δ|=0.03、mean 0.0072、Spearman=1.0、分档一致率 100%（`examples/consistency_report_merged.json`）。
- v1 报告头 `v1.0-frozen · 已冻结`；v2 报告头 `2.0.0-frozen` + 权重来源（model_spec_v2 frozen）。

## 7. 包体积与清理

- 清理 `evals/results/`、`__pycache__` 后：**198 files / ≈2.00MB**（<5MB，无 >1MB 文件；样例输入不含视频/隐私）。
- `python scripts/clean_package.py` 可一键清缓存/评测产物并输出体积（打包前运行）。
- v2 样例仅文本报告与 JSON（无 mp4/帧复制进包）；拆解测试用 ffmpeg 在临时目录生成合成视频。

## 8. 诚实边界与待办

1. **权重已冻结但内容侧仍是弱证据**：content→DEI 仅 v1 冻结的 dim_hook/dim_visual 弱预测（advanced PLS Q²≤0），无实测指标时必须回退 v1 并标 low confidence；不得宣称内容决定导流分或预测成交/GMV。
2. **类别为规则法**：黄金集为规则设计值；K3-K6 `prior_only_uncalibrated`，类内样本小（K4 6/K3 4/K5 2/K6 2），类内 Δ 不显著（CI[0,0]）。报告引用类内差异需附原句：
   「K1/K2 data_direction_check、K3-K6 prior_only_uncalibrated；类内 Δ 不显著（CI[0,0]）。」
3. **DEI 与 v1 不可直接比较**：v1=2 维内容导流力排序；v2=多因子框架综合展示。
4. **指标覆盖不均（全样本非空）**：I1 34 / I2 36 / I3 31 / I4 34 / I5 24 / I6 54 / I7 48 / I8 12 / I9 12；L1 覆盖 I1=17；跨批外推未通过（v1 已证，v2 继承）。
5. **版本锁**：`model_spec_v2.json` / `indicator_scores.csv` 为 Lead 冻结 v2.0.0-frozen；后续任何权重/阈值变更须重新走 Lead 冻结流程并升版本号。
6. **trigger eval 的 with/without skill 实测**仍未回填（骨架 + 20 query 就绪）；人工 κ / 37 条 acceptance gold 待补。

## 9. 复现命令（全部退出码 0）

```bash
cd deliverables/skills/daoliu-quant
python scripts/decompose_video.py --video ../../../data/43/视频.mp4 --transcript ../../../data/43/时间轴文案.txt --outdir /tmp/dl43 --video-id 43
python scripts/pipeline.py --engine v2 --input assets/examples/example_input_43.json --outdir /tmp/run43_v2
python scripts/classify_video.py --features /tmp/run43_v2/04_feature_vector.json --out /tmp/classify43.json
python scripts/score.py --engine v2 --features /tmp/run43_v2/04_feature_vector.json --input assets/examples/example_input_43.json --out /tmp/score_v2.json
python -m unittest discover -s tests -t .
python evals/run_eval.py --mode pipeline
```

## 10. 冻结后 DEI 对拍与验收采纳

### 10.1 对拍（PASS，阈值：ρ≥0.99 或 max|Δ|≤0.5；tier≥0.95）

| 项目 | 结果 | 门槛 |
|---|---|---|
| 对比样本 | valid n=**35/54**（coverage≥0.75） | — |
| Z_d（4 维） | max\|Δ\| = **0.0053** | ≤0.5 |
| W（类别×意图×双标签） | max\|Δ\| = **0.0** | — |
| DEI（ΣW_dZ_d/Σ可用W_d） | max\|Δ\| = **0.0063**；Spearman = **1.0** | ≤0.5 或 ρ≥0.99 ✅ |
| 分档一致率 | **100%**（35/35） | ≥0.95 ✅ |

- 口径：类内权重=18 行 `class_weight_matrix` 直接查表；双标签 0.7/0.3 后投影 ±0.15；`DEI_class` 列为 `DEI` 副本（冻结脚本未重算），以 `W_*`+`Z_*` 现场加权对拍。
- 原始报告：`examples/consistency_report_v2.json`。
- fid 1/42 边界样本：engine 用全局 coverage 门槛输出 diagnostic/NA（与模型 valid 口径的 coverage 边界实现差异），对拍用诊断分覆盖；不影响冻结口径。

### 10.2 modeler 验收采纳与引用规范

- modeler 已采纳本对拍为 v2 验收证据（数值见 §10.1）。
- 版本锁：冻结文件变更须重新走 Lead 冻结流程并升版本号；skill 配置同步更新。
- 报告/PPT 引用类内差异必须附：「K1/K2 data_direction_check、K3-K6 prior_only_uncalibrated；类内 Δ 不显著（CI[0,0]）。」
