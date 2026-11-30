# CHANGELOG

本文件记录 `daoliu-quant` skill 包的所有变更。版本号规则：`MAJOR.MINOR.PATCH`。

## [2.0.0-frozen] - 2026-11-06（Lead 冻结 model_spec_v2 后同步）

- VERSION=2.0.0-frozen；scorecard_v2.model_version=2.0.0-frozen、status=frozen。
- 指标层冻结：I1 .832/I9 .168；I2 .314/I3 .686（I2 总权重 .0838）；I4 .451/I5 .242/I6 .242/I8 .065；I7 1.0。
- 类别层：K1/K2 data_direction_check、K3-K6 γ=1 prior_only_uncalibrated；双标签 0.7/0.3；B1/B2→B 的 intent adjust。
- DEI 冻结阈值：S≥67.04/A≥54.90/B≥46.02/C≥38.52（valid n=35/54，coverage≥0.75）。
- **DEI 对拍 PASS**：n=35，Z max|Δ|≤0.0053、W max|Δ|=0、DEI max|Δ|=0.0063、Spearman=1.0、tier_match=100%。
- 5 样例（冻结权重）：43 55.81/A｜47 51.62/B｜53 47.23/B｜31 70.25/S｜15 60.78/A。
- 报告头 model_version=2.0.0-frozen；新增 CALIBRATION_FROZEN flag；48 tests / 18 evals 重跑。

## [2.0.0-rc] - 2026-11-06（model_spec_v2 v0.9 接入）

- 接入 `model_spec_v2.json`（2.0.0-provisional）：维度层 EB 权重 share .4025/efficiency .2670/scale .2209/traffic .1096（含 bootstrap CI）；指标层组合权重（I1 .817/I9 .183、I2 .382/I3 .618、I4 .449/I5 .235/I6 .235/I8 .082、I7 1.0）；类别层 18 行 K×intent 矩阵 + intent_adjust + 双标签 0.7/0.3；DEI 参考分布百分位阈值（S≥P80/A≥P60/B≥P40/C≥P20）；coverage<0.75 不给有效 DEI（output diagnostic + flag）；v1 兼容模式不变。
- 分类器 v2 规范落地（taxonomy_v2_spec）：Gate 优先级 K6>K3>K1>K5>K4>K2、双标签（primary+secondary+label_weights）、意图 A/B1/B2/C/UNKNOWN（A 一票、B1 挂车、B2 搜索橱窗、UNKNOWN 兜底）、flags（is_live_slice / is_ai_generated / needs_human_review）、quality（config_hash/version/missing_fields）；54 条 replay：primary 54/54、intent family 54/54。
- `pipeline.py --video <mp4> [--transcript] [--semantic]`：视频一等入口（自动 decompose → 特征 → 评分）。
- 分类 golden：`evals/classify_golden.json`（54 replay + 37 条 acceptance golden 子集）+ `evals/files/classify_features_54.csv`。
- QA 修复：score_result_v2.flags 类型统一为对象；decompose 文档路径相对 skill 根目录；推荐 bundled Python 3.12（Pillow）；单元测试当前 **48 tests OK**（v1 39 + v2 9）；报告头 model_version=2.0.0-rc；unittest 命令带 `-t .`；推荐 bundled Python 3.12（Pillow）；decompose 文档路径改为相对 skill 根目录。

## [2.0.0] - 2026-11-06（Round2：视频拆解 + 内容分类 + 多因子 DEI）

### Added（三项核心能力）
- **视频拆解** `scripts/decompose_video.py`：mp4 → ffmpeg 抽帧（fps/宽度可配）+ 场景检测
  （`select='gt(scene,TH)'` + showinfo，失败回退帧差）→ 镜头列表 → 对齐口播时间轴四阶段
  （S1 钩子/S2 产品/S3 CTA机制/S4 引导）→ `decomposition.json`（shots/segments/stage_timeline/stage_stats/keyframes +
  画面统计：亮度/色彩/清晰度/切换率/肤色/近景代理）+ `semantic_coding_template.json`（agent 填画面语义）。
  真实验证：43 视频 → 34 帧/12 镜头/6 分段；31 视频 → 29 帧/15 镜头/5 分段。
- **先分类** `scripts/classify_video.py` + `config/archetypes.yaml`：6 类内容形态（K1 利益机制/K2 效果证明/K3 教程演示/
  K4 剧情情绪/K5 真人种草/K6 无口播纯画面）× 3 类导流意图（A 强进房/B 弱进房/C 无导流意图）→ 类别 + 置信度 +
  触发证据 + 类内权重向量（softmax(log prior + Δ + intent modifier)）；规则全部配置化，10 条 golden 测试。
- **多因子加权评分** `scripts/score.py --engine v2`（`score_v2_engine.py`）：4 效果维度（D-A 份额/D-B 效率/D-C 规模承接/
  D-D 流量能力）+ DEI（类别条件化权重）+ 9 指标级子分（I1-I9，可得者）+ 5 内容因子（F1-F5）+ 权重 ±20% 敏感性区间 +
  置信度/覆盖；无实测指标时用内容代理并标注 `source=proxy` / `DEI_PROXY_ONLY`。v1（model_spec v1.0-frozen）保留兼容（默认 engine=v1）。

### Added（配置/报告/文档/测试）
- `config/scorecard_v2.json` + `config/weights/{indicator,dimension,class}_weights.yaml`（2.0-placeholder，历史；已被 2.0.0-frozen 取代）；
  `config/class_advice.yaml`（类别×意图×维度缺口建议库）；`config/video_decompose.yaml`（ffmpeg/抽帧/场景参数）。
- `scripts/advice_v2.py`（类内建议）、`scripts/report_v2.py`（多因子雷达/指标条/类别卡/类内权重/DEI 敏感性）+ 模板 CSS；
  `pipeline.py --engine v2` 全链路（07_classify/08_score_v2/09_advice_v2/report）。
- 5 条真实样例 v2 端到端：`examples/outputs_v2/{43,47,53,31,15}/`（43 K1×B DEI 69.41 B；47 K2×A 68.81；53 K5×A 67.93；
  31 K2×A 61.13；15 K1×A 77.31）+ `examples/README_v2.md` 对照表。
- `references/taxonomy.md`（分类体系 + report_B 对照 + 类内权重依据）、`references/model_method_v2.md`（多因子框架/权重推导/
  验证/边界）；SKILL.md 升级 v2（新增“拆解视频→先分类→多因子 DEI”工作流，255 行 < 500）。
- 新增 6 份 schema（decomposition/classify_result/score_result_v2 等）；evals 扩到 **18 cases**（v1 13 + v2 5）；
  tests 扩到 **48**（v1 39 + v2 分类 golden 10 条 / DEI 公式 / 敏感性 / 视频拆解）。
- `VALIDATION_v2.md`：v2 验收（拆解真跑、分类 golden、DEI/敏感性、18/18 eval、48 tests、v1 回归）。

### Known limitations
- v2 权重为 **2.0-placeholder**（历史条目，已被 2.0.0-frozen 取代）：当时 DEI 仅框架演示/内部排序；
  等 `work/model/round2/model_spec_v2.json` 到位后替换并冻结 2.0-frozen（协议见 model_method_v2.md §7）。
- 类别判定为规则法（golden 为规则设计值，非人工金标）；类内样本小（K3-K6），Δ 先验为主。
- 无实测指标时 DEI 为“内容导流潜力”代理；与 v1 分数不可直接比较。
- 指标覆盖不均（I1 n=17 / I2 n=36 / I5-I6 n=24 / I7 n=54）；跨批外推未通过（v1 已证，v2 继承）。

## [1.0.0] - 2026-11-06（交付版：model_spec v1.0-frozen 接入）

### Added / Changed（Phase 2）
- **评分卡替换**：`config/scorecard.json` 由 `model_spec.json`（v1.0-frozen）生成——总分 = **0.80×钩子力 + 0.20×画面说服力**；
  8 个维度全部算分（pain/proof/mech/cta/struct 与 coupling 仅诊断、权重 0）；阈值 S≥80.3 / A≥73.2 / B≥67.4 / C≥64.7 / D<64.7；
  缺失策略 neutral/fallback/drop、categorical priors（hook_type/first3s_visual）、normalizer min/max 全部在配置中，脚本零硬编码。
- **score.py** 重写为 model_spec v1 引擎（`scorecard_engine=model_spec_v1`），输出 coverage/confidence/metric_scope/8 维贡献；
  `--model-spec` 支持完整 scorecard / 增量权重阈值覆盖。
- **新增 `scripts/check_consistency.py`**：与 modeler `per_video_scores.csv` 对拍——54 条 max|Δ|=0.03、mean|Δ|=0.0072、
  Spearman=1.0、分档一致率 100%（merged / matrix 两种来源均 PASS）。
- **真实样例**：`assets/examples/example_input_{43,47,53,31,15}.json`（真实文案 + 人工 rubric 编码 + 模型参考值）；
  `examples/outputs/{fid}/` 5 套端到端报告；`examples/consistency_report_*.json`；`examples/README.md` 预测 vs 真实对照表。
  5 条样例分数与 modeler 完全一致（Δ≤0.01）。
- **`VALIDATION.md`**：端到端、对拍、eval（13/13）、测试（39 OK）、诚实边界（中/低档不可分、跨批外推失败、付费混杂）。
- **evals**：13 cases（4 正例 / 3 反例 / 4 边界 / 2 样例回算），run_eval.py 全绿；
  trigger 集 20 条 + 骨架保留（with/without skill 实跑待回填）。
- **tests**：39 个 unittest（schema/YAML、registry↔scorecard 引用、golden 抽取、画面自动指标、评分单调性/降级、
  建议/报告 schema、pipeline 端到端与拒答）。
- **references 更新**：`model_method.md` 用真实权重/验证数字重写；`limitations_and_guardrails.md` 增加实测边界；
  `feature_dictionary.md` 由 registry 重新生成（75 特征 / 9 维度含 context）；`metric_definitions.md`、`optimization_playbook.md`、
  `category_extension_guide.md` 保持并校对。
- **datacontract/schemas**：score_result 升级（8 维/role/in_total_score/coverage/gold_equiv/metric_scope，grade 增加 D）。
- **冻结**：`VERSION=1.0.0`；SKILL frontmatter `metadata.version=1.0.0`、`model_version=1.0-frozen`；
  `config/scorecard.json model_version=1.0-frozen`、status_note 去除 placeholder 表述。

### Known limitations（交付时明确）
- `calibration_status=provisional`：验证证据有限（L1 n=17；E 批 ρ=0.66；L1 CI 含 0）；只做可解释排序/诊断，不承诺点预测/成交/ROI。
- 中/低档不可分；跨批（D/B）外推未通过；未观测投放混杂（付费占比与视频占比 r≈+0.77）；仅适用 E 批同口径 + 底妆 + 付费占比≤35%。
- trigger eval 的 with/without skill 实测未完成（骨架/20 条 query 已就绪）。

## [0.1.0] - 2026-11-06（阶段1：骨架 + 占位权重）

### Added
- 标准 Agent Skills 目录与 `SKILL.md`（渐进披露/工作流/错误处理/边界）。
- 零依赖脚本链：`validate_input` / `extract_text_features` / `extract_visual_features` / `score` / `advice` / `report` / `pipeline`
  + 自研 `_schema`（JSON Schema 子集）与 `_yaml`（YAML 子集）。
- 配置：feature_registry、占位 scorecard、text_keywords、advice_rules、visual_auto_norms、category_pack_schema、
  beauty_base.v1.yaml（底妆品类包）+ `_template.yaml`。
- 5 份 JSON Schema、输入/画面编码/报告模板、34 条建议规则、6 篇 references、11 个 eval cases、unittest 骨架。

## 后续（v1.1 候选）
- trigger eval 实跑回填；新增品类 pack（唇妆/护肤）与对应校准 + eval。
- 报告增加“模型分数区间（bootstrap CI）”；数据接口对接 MCP/平台导出。
- 若获得更多 L1 样本（n≥40），重新校准阈值与权重并更新 VALIDATION。
