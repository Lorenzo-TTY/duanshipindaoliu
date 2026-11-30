# daoliu-quant · 抖音直播导流短视频量化诊断 Agent Skill

> 版本 **2.0.0-frozen**（2026-11-06 Round2）：新增 **视频拆解 + 先分类（K1-K6 × A/B1/B2/C/UNKNOWN）+ 多因子 DEI**；已接入 model_spec_v2 v2.0.0-frozen（v2 权重/阈值）；v1 两维评分卡保留兼容。
> 验收：v1 见 `VALIDATION.md`，v2 见 `VALIDATION_v2.md`；v2 权重来自 model_spec_v2 v2.0.0-frozen（Lead 冻结）。
> 标准：Agent Skills 开放标准（目录 = `SKILL.md` + `scripts/` + `references/` + `assets/` + `config/` + `evals/` + `tests/`）

## 这是什么

把「一条导流短视频能不能把人带进直播间」拆成可解释、可复现、可回归的量化流程：

```
输入（文案时间轴 / 关键帧 / 帧目录 + 品类 + 客户基础信息）
  → 校验与降级决策
  → 文本特征（规则法，可配置词典）
  → 画面特征（自动指标 + rubric 语义编码）
  → 统一特征向量（72 特征 / 7 维度，带证据与置信度）
  → 评分（维度分 → 加权总分 → S/A/B/C/待优化）
  → 分阶段优化建议（钩子/产品介绍/CTA机制/引导话术/画面，P0-P2 + 改写示例）
  → 诊断报告（Markdown + 自包含 HTML：雷达图/时间轴/基准/免责声明）
```

**定位不是“预测成交”**：主目标是平台「短视频引流占比（视频XX%）」，即内容对直播间流量结构的贡献；
穿透率/曝光量/RPM/付费占比都不是本模型的目标。模型只做**排序/分档/诊断**，不做点预测。

## v2 新增三项能力（Round2）

| 能力 | 脚本 | 输入 → 输出 |
|---|---|---|
| **视频拆解** | `scripts/decompose_video.py` | mp4（+可选时间轴文案）→ ffmpeg 抽帧/场景检测/镜头列表 → 对齐四阶段 → `decomposition.json`（分段/镜头/画面统计/关键帧）+ `semantic_coding_template.json` |
| **先分类** | `scripts/classify_video.py` + `config/archetypes.yaml` | feature_vector → 6 类内容形态（K1 利益机制/K2 效果证明/K3 教程演示/K4 剧情情绪/K5 真人种草/K6 无口播纯画面）× 3 类导流意图（A 强进房/B 弱进房/C 无导流意图）→ 类别+置信度+触发证据+类内权重向量 |
| **多因子评分** | `scripts/score.py --engine v2` / `pipeline.py --engine v2` | 特征+分类 → 4 效果维度（份额/效率/规模承接/流量能力）+ DEI + 9 指标子分 + 5 内容因子 + 类别条件化权重 + ±20% 敏感性 + 置信度 → `score_result_v2.json` |

配置：`config/scorecard_v2.json`、`config/weights/{indicator,dimension,class}_weights.yaml`、`config/archetypes.yaml`、
`config/class_advice.yaml`、`config/video_decompose.yaml`；文档：`references/taxonomy.md`、`references/model_method_v2.md`。
报告：`scripts/report_v2.py`（多因子雷达/指标条/类别卡/类内权重/DEI 敏感性）。

```bash
# v2 一步到位（先分类 + 多因子 DEI + 类内建议 + 报告）
python scripts/pipeline.py --engine v2 --input assets/examples/example_input_43.json --outdir examples/outputs_v2/43
# 视频拆解（需要 ffmpeg）
python scripts/decompose_video.py --video ../../../data/43/视频.mp4 --transcript ../../../data/43/时间轴文案.txt --outdir /tmp/dl43   # 路径相对 skill 根目录
```

## 快速开始

```bash
# 依赖：Python 3.10+；pipeline 主干零额外依赖；画面自动指标需 Pillow+numpy（可选 cv2 人脸检测）
python scripts/pipeline.py --input assets/examples/example_input_43.json --outdir /tmp/run_43

# 输出：/tmp/run_43/{report.html, report.md, 01_validation.json, 02_text_features.json,
#        03_visual_features.json, 04_feature_vector.json, 05_score_result.json,
#        06_advice.json, report_manifest.json, pipeline_log.json}

python -m unittest discover -s tests -t . -v   # 回归测试（39 tests）
python evals/run_eval.py --mode pipeline       # 评测（结构化断言）
```

## 目录结构

```
daoliu-quant/
├── SKILL.md                  # 触发条件、7 步工作流、references 路由、错误处理、边界
├── config/
│   ├── feature_registry.json # 特征注册表（唯一事实源：75 特征/9 维度/来源/取值/缺失规则）
│   ├── archetypes.yaml          # v2 分类体系（K1-K6 × A/B/C 规则）
│   ├── scorecard_v2.json        # v2 多因子 DEI 评分卡（placeholder）
│   ├── weights/                 # v2 三层权重（indicator/dimension/class）
│   ├── class_advice.yaml        # v2 类内建议库
│   ├── video_decompose.yaml     # v2 视频拆解参数（ffmpeg/抽帧/场景）
│   ├── scorecard.json        # 评分卡（阶段1占位权重；TODO model_spec）
│   ├── text_keywords.json    # 文本规则词典（可配置，支持品类包扩展）
│   ├── advice_rules.json     # 34 条分阶段优化建议规则（条件+模板）
│   ├── visual_auto_norms.json# 画面自动指标归一化参数
│   ├── category_pack_schema.json
│   └── categories/
│       ├── beauty_base.v1.yaml  # 底妆品类包（核心交付：加品类只改配置）
│       └── _template.yaml       # 新品类模板
├── scripts/
│   ├── validate_input.py        # 输入契约 + 数据缺口 + accept/degrade/refuse
│   ├── extract_text_features.py # 文案时间轴 → 文本特征 + 四阶段切分
│   ├── extract_visual_features.py# 关键帧 → 自动指标；语义模板/合并
│   ├── score.py                 # 特征 → 维度分 → 总分 → 分档
│   ├── advice.py                # 分阶段建议（P0/P1/P2 + 改写示例）
│   ├── report.py                # v1 报告（Markdown + 自包含 HTML + manifest）
│   ├── decompose_video.py       # v2 视频拆解
│   ├── classify_video.py        # v2 先分类
│   ├── score_v2_engine.py       # v2 多因子 DEI 引擎
│   ├── advice_v2.py             # v2 类内建议
│   ├── report_v2.py             # v2 报告渲染
│   ├── pipeline.py              # 端到端 + JSON 日志
│   └── _common.py/_schema.py/_yaml.py  # 零依赖公共模块（schema 校验/YAML 子集/IO）
├── assets/
│   ├── schemas/               # 输入/特征/评分/建议/报告清单 5 份 JSON Schema
│   ├── documents/data_contract.md
│   ├── templates/             # 输入模板、画面语义编码模板、报告 HTML 模板
│   └── examples/example_input_{43,47,53,31,15}.json  # 真实样例
├── references/                # 口径/方法/playbook/边界/品类扩展/特征字典 + taxonomy/model_method_v2
├── evals/                     # evals.json（11 cases）+ trigger_queries.json（20 条）+ run_eval.py
├── tests/                     # unittest 回归集（48 tests：v1 39 + v2 12）
├── CHANGELOG.md / VERSION / LICENSE / README.md
```

## 设计要点

1. **渐进披露**：SKILL.md 只放每次都要用的流程；口径/方法/playbook 下沉 references，正文写明“何时读哪个”。
2. **确定性优先**：特征抽取的规则部分、打分公式、判档、报告渲染、schema 校验全部脚本化；
   agent 只做画面语义编码与建议复核，保证可复现与回归。
3. **品类兼容框架**：主脚本里**没有** `if category == "底妆"`；品类差异全部在 `config/categories/*.yaml`
   （适用判定/权重先验/阈值/词典/话术/校准协议）。新增品类 = 复制模板 + 标定 + 验收，不改代码。
4. **零额外依赖**：自研 JSON Schema 子集校验器与 YAML 子集解析器（标准库），避免 jsonschema/PyYAML
   在甲方环境装不上；画面自动指标可选依赖 Pillow/numpy。
5. **校验门与降级**：每步 schema 校验；缺文案/缺画面/品类不符分别走 degrade/refuse，报告显式标注，
   错误信息带 `code/hint/next_steps` 可自纠。
6. **eval 与回归**：`evals/evals.json` 覆盖正例/反例/边界；`tests/` 覆盖 schema、golden 抽取、
   评分单调性、建议非空、报告生成、流水线；改权重必须重跑。

## 阶段状态

| 项 | 状态 |
|---|---|
| SKILL.md / 脚本 / schema / 品类框架 / tests / evals / references | ✅ 阶段1 完成 |
| 评分卡权重与阈值 | ✅ model_spec v1.0-frozen 已接入（0.80 钩子力 + 0.20 画面说服力；`calibration_status=provisional`（校准证据有限）） |
| 样例报告（预测 vs 真实对照） | ✅ v1 `examples/outputs/` 5 条与 modeler 一致；v2 `examples/outputs_v2/` 5 条（类别+DEI） |
| VALIDATION.md（端到端验收） | ✅ 已产出（对拍/评测/测试/边界） |
| trigger eval 实测（with/without skill） | ⏳ 骨架与 20 条 query 就绪；需 agent 实跑回填（不计入机器验收） |

## 品类扩展（一句话版）

复制 `config/categories/_template.yaml` → 填「采集要求→口径核验→特征映射→权重先验→校准协议→验收标准」
→ 用 20-30 条标定样本校准 → status 改 `active` → 跑 pack 相关 eval。详见 `references/category_extension_guide.md`。

## License

Proprietary —— 内部交付许可；商用/再分发需甲方书面授权。详见 `LICENSE`。
